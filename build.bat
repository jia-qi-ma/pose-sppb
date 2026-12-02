@echo off
REM 重新打包 SPPB 评估助手（改动代码后运行这个）
REM 注意：matplotlib 的 PDF 后端是动态导入的，必须显式 --hidden-import，
REM       否则打包后能算出分、却在导出 PDF 时崩掉。

cd /d "%~dp0"

if exist "dist\SPPB评估助手" (
    echo 移动旧产物...
    if exist "dist\_old" rmdir /s /q "dist\_old" 2>nul
    move "dist\SPPB评估助手" "dist\_old" >nul
)

.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed ^
    --name SPPB评估助手 ^
    --add-data "pose_landmarker_lite.task;." ^
    --collect-all mediapipe ^
    --hidden-import matplotlib.backends.backend_pdf ^
    --hidden-import matplotlib.backends.backend_agg ^
    sppb_app.py

if exist "dist\SPPB评估助手\SPPB评估助手.exe" (
    copy /y "使用说明.md" "dist\SPPB评估助手\" >nul
    echo.
    echo 打包完成: dist\SPPB评估助手\SPPB评估助手.exe
) else (
    echo.
    echo 打包失败，请查看上面的报错。
)
pause
