import asyncio
import json
try:
    import websockets
except ImportError:
    print("Please install: pip install websockets")
    exit(1)

import pytest


@pytest.mark.manual
@pytest.mark.skip(
    reason="Requires a live OpenClaw server on ws://localhost:8000/v1/chat/ws "
    "(Phase 0 finding: not run in Phase 0/1). This is a manual verification "
    "script, not an automated test -- run directly via "
    "`python tests/test_websocket.py` against a running server."
)
async def test_ws():
    uri = "ws://localhost:8000/v1/chat/ws"
    async with websockets.connect(uri) as websocket:
        request = {
            "model": "auto",
            "messages": [
                {"role": "user", "content": "Tell me a short joke."}
            ],
            "stream": True
        }
        
        print(f"Sending request to {uri}...")
        await websocket.send(json.dumps(request))
        
        print("Receiving response...")
        try:
            while True:
                response = await websocket.recv()
                print(f"Received: {response}")
                if "[DONE]" in response:
                    break
        except websockets.exceptions.ConnectionClosedOK:
            print("Connection closed normally")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_ws())
