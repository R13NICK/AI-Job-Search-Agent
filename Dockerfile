FROM python:3.12-slim
WORKDIR /app
COPY agent.py sources.py history.py coaching.py board.py ./
COPY example example
COPY web web
ENV BIND=0.0.0.0
CMD ["python","-u","agent.py","serve"]
