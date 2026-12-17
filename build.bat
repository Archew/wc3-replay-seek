@echo off
rem Builds dist\WC3 Replay Seek\WC3 Replay Seek.exe and release\WC3-Replay-Seek-win64.zip
pip install -r requirements.txt pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --windowed --name "WC3 Replay Seek" --icon "%~dp0assets\icon.ico" ^
  --add-data "%~dp0assets;assets" --collect-all winrt --collect-all tkinterdnd2 --collect-binaries imageio_ffmpeg ^
  --distpath dist --workpath build --specpath build "WC3 Replay Seek.pyw" || exit /b 1
"dist\WC3 Replay Seek\WC3 Replay Seek.exe" --selftest selftest.json
if errorlevel 1 (echo Self-test FAILED, see selftest.json & exit /b 1)
if not exist release mkdir release
powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\WC3 Replay Seek' -DestinationPath 'release\WC3-Replay-Seek-win64.zip'"
echo Done: release\WC3-Replay-Seek-win64.zip
