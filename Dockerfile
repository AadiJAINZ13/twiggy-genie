FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home --uid 10001 genie && mkdir /state && chown genie:genie /state
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=genie:genie . .
USER genie
RUN python -m twiggy_catalog
ENV PORT=8010 TWIGGY_USER_DB=/state/twiggy_users.sqlite3 PYTHONUNBUFFERED=1
EXPOSE 8010
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
