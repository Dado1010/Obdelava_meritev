@echo off
setlocal

:: ============================================================
:: KONFIGURACIJA
:: ============================================================
set "ProjectDir=C:\Users\EM4403\OneDrive - Elektro Maribor\PythonSkripte\Obdelava Moči\ObdelavaMoči1.5"
set "PythonExe=C:\Users\EM4403\AppData\Local\Programs\Python\Python312\python.exe"
set "ScriptName=moci.py"
set "AppName=ObdelavaMoci_1.5"
set "IconName=logo.ico"
set "ImageName=logo.png"

:: ============================================================
:: PRIPRAVA
:: ============================================================
echo Postavljam radni direktorij...
cd /d "%ProjectDir%"

echo Provjeravam PyInstaller...
"%PythonExe%" -m pip install pyinstaller --quiet

echo Cistim stare foldere...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "%AppName%.spec" del "%AppName%.spec"

:: ============================================================
:: IZGRADNJA (BUILD)
:: ============================================================
echo Pokrecem PyInstaller...
echo Ovo moze potrajati minutu-dvije...

"%PythonExe%" -m PyInstaller ^
    --noconfirm ^
    --onedir ^
    --windowed ^
    --clean ^
    --name "%AppName%" ^
    --icon "%IconName%" ^
    --add-data "%ImageName%;." ^
    --collect-all "customtkinter" ^
    --hidden-import "openpyxl" ^
    --hidden-import "PIL" ^
    --hidden-import "matplotlib" ^
    "%ScriptName%"

:: ============================================================
:: ZAVRSETAK
:: ============================================================
if %errorlevel% equ 0 (
    echo.
    echo ------------------------------------------------
    echo USPJEH! Aplikacija je kreirana.
    echo Nalazi se u folderu: dist\%AppName%
    echo ------------------------------------------------
    echo Otvaram folder...
    start "" "%ProjectDir%\dist\%AppName%"
) else (
    echo.
    echo DOSLO JE DO GRESKE! Provjeri poruke iznad.
)

pause