FROM python:3.12-slim

WORKDIR /app

# Install Node.js 22 for Task 2 (TypeScript / Express)
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies for Task 1, Task 3, and the Gateway
COPY task1-knowledge-brain/requirements.txt ./task1-knowledge-brain/requirements.txt
COPY task3-meeting-to-scope/requirements.txt ./task3-meeting-to-scope/requirements.txt
RUN pip install --no-cache-dir -r task1-knowledge-brain/requirements.txt \
    && pip install --no-cache-dir -r task3-meeting-to-scope/requirements.txt

# Install & compile Task 2 (TypeScript -> dist/server.js)
COPY task2-inbox-agent/package*.json ./task2-inbox-agent/
RUN cd task2-inbox-agent && npm install --include=dev
COPY task2-inbox-agent ./task2-inbox-agent
RUN cd task2-inbox-agent && npm run build

# Copy remaining backend services & unified gateway
COPY task1-knowledge-brain ./task1-knowledge-brain
COPY task3-meeting-to-scope ./task3-meeting-to-scope
COPY gateway ./gateway

ENV PORT=8000
EXPOSE 8000

CMD ["python", "gateway/main.py"]
