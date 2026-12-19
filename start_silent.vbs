Set Fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")

ScriptDirectory = Fso.GetParentFolderName(WScript.ScriptFullName)
BotPath = Fso.BuildPath(ScriptDirectory, "bot.py")
PythonPath = WshShell.ExpandEnvironmentStrings( _
    "%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" _
)
CommandInterpreter = WshShell.ExpandEnvironmentStrings("%COMSPEC%")

Set Wmi = GetObject("winmgmts:\\.\root\cimv2")
Set RunningBots = Wmi.ExecQuery( _
    "SELECT CommandLine FROM Win32_Process WHERE CommandLine IS NOT NULL" _
)
For Each RunningBot In RunningBots
    If InStr(1, RunningBot.CommandLine, BotPath, vbTextCompare) > 0 Or _
        (InStr(1, RunningBot.CommandLine, PythonPath, vbTextCompare) > 0 And _
        InStr(1, RunningBot.CommandLine, "bot.py", vbTextCompare) > 0) Then
        WScript.Quit 0
    End If
Next

WshShell.CurrentDirectory = ScriptDirectory
Command = Chr(34) & CommandInterpreter & Chr(34) & " /d /c " & _
    Chr(34) & Chr(34) & PythonPath & Chr(34) & " " & _
    Chr(34) & BotPath & Chr(34) & " >NUL 2>&1" & Chr(34)
On Error Resume Next
WshShell.Run Command, 0, False
If Err.Number <> 0 Then
    WScript.Echo "Gagal menjalankan Yukinoshita: " & Err.Description
    WScript.Quit 1
End If