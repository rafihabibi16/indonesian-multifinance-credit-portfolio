@echo off
title Indonesian Multifinance Credit Portfolio Dashboard
cd /d "%~dp0"
echo Starting Indonesian Multifinance Streamlit Dashboard...
python -m streamlit run app.py
pause
