@echo off
echo ===================================================
echo     Lancement du site Web Saphil House
echo ===================================================
echo Ouverture automatique de index.html dans votre navigateur...
start "" "%~dp0index.html"
echo.
echo Vous pouvez egalement lancer un serveur local avec Python :
echo python -m http.server 3000
echo.
