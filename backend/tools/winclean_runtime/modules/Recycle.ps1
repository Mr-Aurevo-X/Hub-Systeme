# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

# Recycle Bin only, never a permanent delete.
# What does not fit in the bin (too big, drive without a bin, bin turned off) is deleted for good,
# without a word, as soon as Windows is told not to ask. Asking Windows is not enough: for a file
# larger than the bin, IFileOperation still announces TSF_DELETE_RECYCLE_IF_POSSIBLE and then
# deletes it. So the drive, the bin settings and the size are checked first, and the item is only
# handed to Windows when the bin can take it. The sink stays as a second barrier.

$Global:WinCleanRecycleSource = @'
using System;
using System.Runtime.InteropServices;
using System.Text;

namespace PCCommand
{
    [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IShellItem { }

    [ComImport, Guid("04b0f1a7-9490-44bc-96e1-4296a31252e2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileOperationProgressSink
    {
        [PreserveSig] int StartOperations();
        [PreserveSig] int FinishOperations(int hr);
        [PreserveSig] int PreRenameItem(uint flags, IntPtr item, IntPtr name);
        [PreserveSig] int PostRenameItem(uint flags, IntPtr item, IntPtr name, int hr, IntPtr made);
        [PreserveSig] int PreMoveItem(uint flags, IntPtr item, IntPtr folder, IntPtr name);
        [PreserveSig] int PostMoveItem(uint flags, IntPtr item, IntPtr folder, IntPtr name, int hr, IntPtr made);
        [PreserveSig] int PreCopyItem(uint flags, IntPtr item, IntPtr folder, IntPtr name);
        [PreserveSig] int PostCopyItem(uint flags, IntPtr item, IntPtr folder, IntPtr name, int hr, IntPtr made);
        [PreserveSig] int PreDeleteItem(uint flags, IntPtr item);
        [PreserveSig] int PostDeleteItem(uint flags, IntPtr item, int hr, IntPtr made);
        [PreserveSig] int PreNewItem(uint flags, IntPtr folder, IntPtr name);
        [PreserveSig] int PostNewItem(uint flags, IntPtr folder, IntPtr name, IntPtr template, uint attributes, int hr, IntPtr item);
        [PreserveSig] int UpdateProgress(uint total, uint done);
        [PreserveSig] int ResetTimer();
        [PreserveSig] int PauseTimer();
        [PreserveSig] int ResumeTimer();
    }

    // Only DeleteItem, PerformOperations and the calls around them are used: the other lines
    // keep the order of the methods of the interface.
    [ComImport, Guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileOperation
    {
        void Advise();
        void Unadvise();
        void SetOperationFlags(uint flags);
        void SetProgressMessage();
        void SetProgressDialog();
        void SetProperties();
        void SetOwnerWindow();
        void ApplyPropertiesToItem();
        void ApplyPropertiesToItems();
        void RenameItem();
        void RenameItems();
        void MoveItem();
        void MoveItems();
        void CopyItem();
        void CopyItems();
        void DeleteItem(IShellItem item, IFileOperationProgressSink sink);
        void DeleteItems();
        void NewItem();
        [PreserveSig] int PerformOperations();
        [return: MarshalAs(UnmanagedType.Bool)] bool GetAnyOperationsAborted();
    }

    [ClassInterface(ClassInterfaceType.None)]
    public sealed class RecycleSink : IFileOperationProgressSink
    {
        public bool Refused;
        public int Error;

        public int PreDeleteItem(uint flags, IntPtr item)
        {
            if ((flags & 0x80) != 0) return 0;           // TSF_DELETE_RECYCLE_IF_POSSIBLE
            Refused = true;
            return unchecked((int)0x80004004);           // E_ABORT: the item stays where it is
        }

        public int PostDeleteItem(uint flags, IntPtr item, int hr, IntPtr made)
        {
            if (hr < 0 && Error == 0) Error = hr;
            return 0;
        }

        public int StartOperations() { return 0; }
        public int FinishOperations(int hr) { return 0; }
        public int PreRenameItem(uint flags, IntPtr item, IntPtr name) { return 0; }
        public int PostRenameItem(uint flags, IntPtr item, IntPtr name, int hr, IntPtr made) { return 0; }
        public int PreMoveItem(uint flags, IntPtr item, IntPtr folder, IntPtr name) { return 0; }
        public int PostMoveItem(uint flags, IntPtr item, IntPtr folder, IntPtr name, int hr, IntPtr made) { return 0; }
        public int PreCopyItem(uint flags, IntPtr item, IntPtr folder, IntPtr name) { return 0; }
        public int PostCopyItem(uint flags, IntPtr item, IntPtr folder, IntPtr name, int hr, IntPtr made) { return 0; }
        public int PreNewItem(uint flags, IntPtr folder, IntPtr name) { return 0; }
        public int PostNewItem(uint flags, IntPtr folder, IntPtr name, IntPtr template, uint attributes, int hr, IntPtr item) { return 0; }
        public int UpdateProgress(uint total, uint done) { return 0; }
        public int ResetTimer() { return 0; }
        public int PauseTimer() { return 0; }
        public int ResumeTimer() { return 0; }
    }

    public static class Recycler
    {
        [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
        [return: MarshalAs(UnmanagedType.Interface)]
        static extern IShellItem SHCreateItemFromParsingName(string path, IntPtr context, [In] ref Guid iid);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool GetVolumePathName(string path, StringBuilder root, uint length);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool GetVolumeNameForVolumeMountPoint(string root, StringBuilder name, uint length);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern uint GetDriveType(string root);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool GetDiskFreeSpaceEx(string folder, out ulong free, out ulong total, out ulong totalFree);

        // "{guid}" and size of the fixed local disk that holds the path; "" for the others
        // (network, removable, subst): those have no Recycle Bin.
        public static string BinVolume(string path, out long bytes)
        {
            bytes = 0;
            StringBuilder root = new StringBuilder(1024);
            StringBuilder name = new StringBuilder(64);
            ulong free, total, totalFree;
            if (path.StartsWith(@"\\") || !GetVolumePathName(path, root, 1024)) return "";
            if (GetDriveType(root.ToString()) != 3) return "";      // DRIVE_FIXED
            if (!GetVolumeNameForVolumeMountPoint(root.ToString(), name, 64)) return "";
            if (!GetDiskFreeSpaceEx(root.ToString(), out free, out total, out totalFree)) return "";
            bytes = (long)total;
            string volume = name.ToString();
            int start = volume.IndexOf('{'), end = volume.IndexOf('}');
            return start < 0 || end < start ? "" : volume.Substring(start, end - start + 1);
        }

        // 0: in the bin. 1: refused, it would have been deleted for good. Else the failing HRESULT.
        public static int Recycle(string path)
        {
            Guid iid = typeof(IShellItem).GUID;
            IShellItem item = SHCreateItemFromParsingName(path, IntPtr.Zero, ref iid);
            Type type = Type.GetTypeFromCLSID(new Guid("3ad05575-8857-4850-9277-11b85bdb8e09"));
            IFileOperation operation = (IFileOperation)Activator.CreateInstance(type);
            try
            {
                RecycleSink sink = new RecycleSink();
                // FOFX_RECYCLEONDELETE, and no window at all: FOF_ALLOWUNDO, SILENT, NOCONFIRMATION, NOERRORUI.
                operation.SetOperationFlags(0x00080000 | 0x40 | 0x4 | 0x10 | 0x400);
                operation.DeleteItem(item, sink);
                int hr = operation.PerformOperations();
                if (sink.Refused) return 1;
                if (sink.Error != 0) return sink.Error;
                if (hr < 0) return hr;
                return operation.GetAnyOperationsAborted() ? unchecked((int)0x80004004) : 0;
            }
            finally
            {
                Marshal.ReleaseComObject(operation);
                Marshal.ReleaseComObject(item);
            }
        }
    }
}
'@

function Get-WinCleanBinSettings {
    # What the user or a policy set for the Recycle Bin of a volume ("{guid}").
    param([Parameter(Mandatory)][string]$Volume)
    $root = 'Software\Microsoft\Windows\CurrentVersion'
    $set = Get-ItemProperty -LiteralPath "HKCU:\$root\Explorer\BitBucket\Volume\$Volume" -ErrorAction SilentlyContinue
    $policies = @("HKCU:\$root\Policies\Explorer", "HKLM:\$root\Policies\Explorer" |
        ForEach-Object { Get-ItemProperty -LiteralPath $_ -ErrorAction SilentlyContinue })
    return @{
        Off     = [bool]($set.NukeOnDelete -eq 1 -or @($policies | Where-Object { $_.NoRecycleFiles -eq 1 }).Count)
        MaxMB   = $set.MaxCapacity   # $null: never set, Windows picks a size
        Percent = @($policies | ForEach-Object { $_.RecycleBinSize } | Where-Object { $_ })[0]
    }
}

function Measure-WinCleanBinItem {
    # Room the item takes (whole clusters) and its longest path. Links are not followed.
    param([Parameter(Mandatory)][string]$Path)
    $bytes = [long]0
    $longest = 0
    $todo = New-Object System.Collections.Stack
    $todo.Push((Get-Item -LiteralPath $Path -Force -ErrorAction Stop))
    while ($todo.Count) {
        $item = $todo.Pop()
        if ($item.FullName.Length -gt $longest) { $longest = $item.FullName.Length }
        if ($item -is [IO.FileInfo]) { $bytes += [long]([math]::Ceiling($item.Length / 4096) * 4096) }
        elseif (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            foreach ($child in $item.EnumerateFileSystemInfos()) { $todo.Push($child) }
        }
    }
    return @{ Bytes = $bytes; Longest = $longest }
}

function Get-WinCleanBinRefusal {
    # '' when the Recycle Bin of this drive can take the item, else why it cannot.
    param([Parameter(Mandatory)][string]$Path)
    $noBin = 'Pas de corbeille pour ce disque : rien n''a été supprimé'
    $tooLong = 'Chemin trop long pour la corbeille : rien n''a été supprimé'
    # Deleting what is already in the bin is for good.
    if ($Path -match '\\\$Recycle\.Bin(\\|$)') { return 'Chemin système protégé' }
    $size = [long]0
    $volume = [PCCommand.Recycler]::BinVolume($Path, [ref]$size)
    if (-not $volume) { return $noBin }
    $set = Get-WinCleanBinSettings -Volume $volume
    if ($set.Off) { return $noBin }
    $max = if ($null -ne $set.MaxMB) { [long]$set.MaxMB * 1MB } else { [long]($size * 0.05) }
    if ($set.Percent) { $max = [math]::Min($max, [long]($size * $set.Percent / 100)) }
    try { $item = Measure-WinCleanBinItem -Path $Path }
    catch [IO.PathTooLongException] { return $tooLong }
    if ($item.Longest -ge 260) { return $tooLong }
    # A margin under the limit: what Windows counts may be a little more.
    if ($item.Bytes -gt $max * 0.95) { return 'Trop gros pour la corbeille : rien n''a été supprimé' }
    return ''
}

function Move-WinCleanToRecycleBin {
    # '' once the file or folder is in the Recycle Bin, else why it stayed where it is.
    param([Parameter(Mandatory)][string]$Path)
    if (-not ('PCCommand.Recycler' -as [type])) {
        Add-Type -TypeDefinition $Global:WinCleanRecycleSource -ErrorAction Stop
    }
    $why = Get-WinCleanBinRefusal -Path $Path
    if ($why) { return $why }
    $code = [PCCommand.Recycler]::Recycle($Path)
    if ($code -eq 1) { return 'Pas de corbeille pour ce disque : rien n''a été supprimé' }
    if ($code -ne 0) { return [Runtime.InteropServices.Marshal]::GetExceptionForHR($code).Message }
    if (Test-Path -LiteralPath $Path) { return 'Toujours présent après envoi à la Corbeille' }
    return ''
}
