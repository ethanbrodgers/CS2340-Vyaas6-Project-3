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
