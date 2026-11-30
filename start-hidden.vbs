' Chay phan mem an (khong hien cua so den). Dung cho khoi dong cung Windows.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
sh.Run """" & dir & "\.venv\Scripts\pythonw.exe"" app.py --no-browser", 0, False
