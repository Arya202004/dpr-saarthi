@echo off
REM Optional: installs the eDOCr2 drawing-OCR engine (reference: Hugging Face Space jeyanthangj2004/ocr, code: github.com/javvi51/edocr2)
cd /d "%~dp0"
if not exist vendor mkdir vendor
if not exist models\edocr2 mkdir models\edocr2
if not exist vendor\edocr2 git clone https://github.com/javvi51/edocr2 vendor\edocr2
python -m pip install -r vendor\edocr2\requirements.txt
echo Downloading recogniser weights (about 67 MB each) from the GitHub release named in the Space README (v1.0.0)...
curl -L -o models\edocr2\recognizer_gdts.keras https://github.com/javvi51/edocr2/releases/download/v1.0.0/recognizer_gdts.keras
curl -L -o models\edocr2\recognizer_dimensions_2.keras https://github.com/javvi51/edocr2/releases/download/v1.0.0/recognizer_dimensions_2.keras
echo.
echo Done. If a download failed, open https://github.com/javvi51/edocr2/releases and save the two .keras files into models\edocr2\
echo Then restart START_DPR_GUARDIAN.bat - Settings will show eDOCr2 as available.
pause
