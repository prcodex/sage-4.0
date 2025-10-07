#!/usr/bin/env python3
import subprocess
import time

print("Starting SAGE 4.0 with fixed filter logic...")

# Kill any existing
subprocess.run(['pkill', '-f', 'sage4_interface'], capture_output=True)
time.sleep(1)

# Start new
process = subprocess.Popen(
    ['python3', '/home/ubuntu/newspaper_project/sage4_interface_fixed.py'],
    stdout=open('/home/ubuntu/newspaper_project/sage4.log', 'w'),
    stderr=subprocess.STDOUT,
    start_new_session=True
)

print(f"Started SAGE 4.0 with PID: {process.pid}")
time.sleep(5)

# Test connection
import requests
try:
    response = requests.get('http://localhost:8540/health', timeout=3)
    data = response.json()
    print(f"✅ SAGE 4.0 is running: {data.get('status')}")
    print(f"   Total items: {data.get('total_items')}")
except:
    print("❌ SAGE 4.0 failed to start")
    print("Check logs: tail -50 /home/ubuntu/newspaper_project/sage4.log")
