' Inicia Komorebi + whkd + Zebar em segundo plano sem abrir janelas de console/Windows Terminal
Set shell = CreateObject("WScript.Shell")
shell.Run "pwsh.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""C:\Users\forro\start-komorebi.ps1""", 0, False
