FROM python:3.13-alpine
# The RSS feed uses New Zealand local time, including daylight saving.
RUN apk add --no-cache tzdata
WORKDIR /app
COPY backend.py make_icons.py favicon.svg site.webmanifest ./
COPY favicon.ico favicon-16x16.png favicon-32x32.png apple-touch-icon.png icon-192.png icon-512.png icon-maskable-512.png ./
COPY web/ ./web/
ENV DATA_DIR=/data PORT=8080
VOLUME ["/data"]
CMD ["python3", "backend.py", "serve"]
