FROM python:3.11-slim

WORKDIR /app

# Install uv for fast package management
RUN pip install uv

# Copy project files
COPY pyproject.toml .
COPY src/ ./src/

# Install dependencies
RUN uv pip install --system fastmcp tweepy python-dotenv

# Expose port for HTTP transport
EXPOSE 8000

# Run the server
CMD ["python", "-m", "src.server"]
