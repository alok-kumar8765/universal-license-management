services:
  web:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: uls-license-server
    restart: unless-stopped
    env_file:
      - .env
    ports:
      - "8000:8000"
    volumes:
      - ./data:/app/data