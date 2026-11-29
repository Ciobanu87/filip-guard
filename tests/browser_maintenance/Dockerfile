FROM mcr.microsoft.com/playwright/python:v1.62.0-noble
WORKDIR /app
RUN python -m pip install --no-cache-dir playwright==1.62.0 'cryptography>=44,<49'
COPY . /app
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "tests/browser_maintenance/run.py"]
