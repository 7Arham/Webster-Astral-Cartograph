import os, logging
from repopilot.app import app
if __name__ == '__main__':
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host='127.0.0.1', port=int(os.getenv('PORT','8000')))
