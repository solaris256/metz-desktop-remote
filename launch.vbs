Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = dir & "\dist\MetzRemote\MetzRemote.exe"
If fso.FileExists(exePath) Then
    shell.CurrentDirectory = dir & "\dist\MetzRemote"
    shell.Run """" & exePath & """", 1, False
Else
    shell.CurrentDirectory = dir
    shell.Run "pythonw.exe """ & dir & "\remote_app.py""", 0, False
End If
