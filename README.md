# CS2340 Project 3
RAG chatbot to assist natural disaster victims with relocation.

## Setup

1. Clone the repo
    - In a terminal, navigate to the folder where you want to create this project folder on your computer
    - Run `git clone https://github.com/ethanbrodgers/CS2340-Vyaas6-Project-3.git`
2. Set up virtual environment
    - Ensure you have Python 3.14 installed
    - In the root directory: `python -m venv .venv`
    - This will create a `/.venv` folder containing your dependencies for this project
3. Activate the virtual environment
    - Do this anytime you want to run the project
    - The command depends on your terminal/OS
        - Bash: `source .venv/bin/activate`
        - Command Prompt: `.venv\Scripts\activate`
        - PowerShell: `.\.venv\Scripts\Activate.ps1`
        - Mac: `source .venv/bin/activate`
    - All subsequent commands in your current terminal session will be interpreted in the context of your virtual environment. This includes `python`, which will look for any packages in `/.venv`. You should get some visual indication of this, like `(.venv)` before your current directory
4. Install packages
    - `pip install -r requirements.txt`
5. Run server
    - `python manage.py runserver`
    - This will run your server at a localhost socket, such as `localhost://8000`
    - This will also initialize your database in `db.sqlite3`
6. Make database migrations
    - This step fully sets up your sqlite file to track your current set of models. Run this during project setup and after any modifications to your models.
    - Stop the server with `ctrl`+`C`
    - `python manage.py makemigrations`
    - `python manage.py migrate`
7. Deactivate venv
    - If you ever want to use your terminal for something else, deactive your virtual environment
    - run `deactivate`

## Chat backend

Set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` in the server environment before using the chat endpoint. Do not commit the API key. In PowerShell, set these values in the terminal that will run Django.

The endpoint accepts a JSON `POST` to `/api/chat/` with a required `message` and an optional `conversation_id`. The response contains the `conversation_id` and an assistant `message`. Send the returned conversation ID with later messages to continue that chat. Anonymous conversations are scoped to the browser session.

## Temporary chat page

The browser chat page and its opening greeting are temporary prototypes for local testing, not required final frontend designs. The frontend team is free to replace, rework, or remove the page, its JavaScript, and its chat-specific styles. The root page route may also be changed or removed; coordinate any routing changes as needed. Keep the `/api/chat/` backend contract intact, or coordinate with the backend team before changing it.

## Fun Riddle

A girl gets into a car accident and is sent the hospital. However, the surgeon takes one look at her and says: "I cannot operate on her as she is my daughter." She is then taken to another hospital, but that surgeon says the same thing. She is then taken to the last hospital, but when the surgeon there looked at her, they remarked the same phrase as the last two did. How can this be if the girl only has two parents? 