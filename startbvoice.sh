$root="c:\Users\timso\OneDrive\Desktop\Code\omni-app"
Start-Process python -ArgumentList "-m main_server" -WorkingDirectory "$root\backend" | Out-Null
Start-Process python -ArgumentList "server.py" -WorkingDirectory "$root\backend\feature\voice-agent" | Out-Null