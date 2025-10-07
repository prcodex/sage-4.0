#!/bin/bash
#
# SAGE 4.0 Deployment Script
# Single LanceDB Architecture
# October 7, 2025
#

echo "================================"
echo "   SAGE 4.0 Deployment Script   "
echo "================================"
echo ""

# Check Python version
echo "Checking Python version..."
python3 --version

# Install dependencies
echo ""
echo "Installing dependencies..."
pip3 install -r requirements.txt

# Check AWS credentials
echo ""
echo "Checking AWS credentials..."
if [ -z "$AWS_ACCESS_KEY_ID" ]; then
    echo "WARNING: AWS_ACCESS_KEY_ID not set"
    echo "Please set your AWS credentials:"
    echo "  export AWS_ACCESS_KEY_ID=your_key"
    echo "  export AWS_SECRET_ACCESS_KEY=your_secret"
    echo "  export AWS_DEFAULT_REGION=us-west-2"
else
    echo "✓ AWS credentials found"
fi

# Set default port if not specified
if [ -z "$PORT" ]; then
    export PORT=8540
    echo ""
    echo "Using default port: 8540"
fi

# Start SAGE 4.0
echo ""
echo "Starting SAGE 4.0 on port $PORT..."
echo "Access at: http://localhost:$PORT"
echo ""
echo "Press Ctrl+C to stop"
echo "================================"
echo ""

python3 sage4_interface.py
