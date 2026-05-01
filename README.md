# 🚀 Leaky Bucket Gateway Simulator

This project simulates an API Gateway using the Leaky Bucket algorithm to control network traffic and prevent server overload.

## ⚙️ Features
- Client–Gateway–Server architecture
- Rate limiting using Leaky Bucket
- Multithreaded request handling
- Real-time visualization (matplotlib)
- Packet drop simulation under high load

## 🧠 How it Works
Incoming requests are stored in a queue.  
If the queue is full → requests are dropped.  
Accepted requests are forwarded at a fixed rate.

## ▶️ How to Run
Double click:
start.bat