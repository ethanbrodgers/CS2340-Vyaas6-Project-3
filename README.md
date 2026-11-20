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
    - Run this again whenever you pull changes that update `requirements.txt`
5. Create your `.env` file
    - Copy `.env.example` to a new file named `.env` in the root directory
    - Fill in `ANTHROPIC_API_KEY` to use the chatbot. The other values can stay as they are for local development
    - Never commit `.env`. It is already in `.gitignore`
6. Run server
    - `python manage.py runserver`
    - This will run your server at a localhost socket, such as `localhost://8000`
    - This will also initialize your database in `db.sqlite3`
7. Make database migrations
    - This step fully sets up your sqlite file to track your current set of models. Run this during project setup and after any modifications to your models.
    - Stop the server with `ctrl`+`C`
    - `python manage.py makemigrations`
    - `python manage.py migrate`
8. Deactivate venv
    - If you ever want to use your terminal for something else, deactive your virtual environment
    - run `deactivate`

## Chat backend

Set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` in your `.env` file (see Setup step 5) before using the chat endpoint. Use a model ID available to your Anthropic account. Environment variables set in your terminal take priority over `.env` if both are present.

The endpoint accepts a JSON `POST` to `/api/chat/` with a required `message` and an optional `conversation_id`. The response contains the `conversation_id` and an assistant `message`. Send the returned conversation ID with later messages to continue that chat. Anonymous conversations are scoped to the browser session.

Each message (in `/api/chat/` and in `/api/conversations/<id>/`) has `role`, `content`, `sources`, and `warning`:

- `sources` lists the documents the assistant cited, as `{"number", "title", "url"}`. The number matches the `[n]` markers in `content`. `url` is `null` if the document has since been deleted.
- `warning` is a message for the user when document search failed and the answer is not based on the reference documents, and `null` otherwise.

`/documents/<id>/view/` redirects to the page for a cited document. It returns 404 for missing documents and chat memories. Text documents redirect to `/documents/<id>/text/`, which shows the document's full text.

## Chat map

The chat page's "Enable map" button shows a map with a pin for each place named in the open conversation. While writing a reply, the assistant also lists the places it and the user named; the app removes that list before saving or showing the reply, so `/api/chat/` is unchanged. After the reply is sent, a background step searches the reference documents for each place and asks the model for any address or coordinates the documents state. Addresses are turned into coordinates with [OpenStreetMap Nominatim](https://nominatim.org/) (free, no API key, limited to one request per second). A place the documents give no location for is looked up by name and its pin is labeled approximate.

`GET /map/conversations/<id>/locations/` returns the signed-in user's places for one conversation:

- `{"conversation_id", "pending", "locations": [{"name", "status", "address", "latitude", "longitude", "approximate"}]}`
- `status` is `pending`, `located`, `not_found`, or `failed`. `pending` is `true` while any lookup is still running; the chat page checks again every 2 seconds until it is `false`.
- It returns 401 when signed out and 404 for a missing conversation or one owned by another user.

Each located place has links that open it in Google Maps, Apple Maps, or OpenStreetMap in a new tab. The logos come from [Simple Icons](https://simpleicons.org/) on the jsDelivr CDN.

Pins come from the reference documents only when a document states the place's address. To give the assistant addresses to work with, add these on the Database page as web links:

- `https://www.hud.gov/contactus/local` (HUD field offices in every state)
- Announcements of Disaster Recovery Centers that are open now, such as `https://www.tpr.org/news/2026-11-11/san-antonio-and-kerrville-open-fema-disaster-recovery-centers-for-texans-hit-by-summer-storms`. These centers are temporary, so delete the document once its centers close.

fema.gov and rd.usda.gov refuse the app's downloader. To use one of their pages, save it as a PDF in your browser and use PDF upload.

Optional setting: `MAP_GEOCODER_USER_AGENT` names the app in each Nominatim request, as its usage policy requires. It defaults to `Project3-Map/1.0`. On PythonAnywhere, free accounts can only reach an approved list of sites; if `nominatim.openstreetmap.org` is blocked there, places are listed as not placed on the map.

## Reference documents

The chatbot searches the documents loaded into the database before every reply. After setup and migrations, load the text files in `ragdocstxt/`:

- `python manage.py load_ragdocs`
- Each `.txt` file becomes a document titled with its file name. Run the command again after adding or editing files; existing documents are updated instead of duplicated. Documents whose files were deleted are not removed.
- The first run takes a few minutes while the passages are embedded.

## Temporary chat page

The browser chat page and its opening greeting are temporary prototypes for local testing, not required final frontend designs. The frontend team is free to replace, rework, or remove the page, its JavaScript, and its chat-specific styles. The root page route may also be changed or removed; coordinate any routing changes as needed. Keep the `/api/chat/` backend contract intact, or coordinate with the backend team before changing it.

## Deploying to PythonAnywhere

1. In a Bash console on PythonAnywhere, clone the repo, create a virtual environment with the same Python version used locally, and run `pip install -r requirements.txt`
2. Create a `.env` file in the project root from `.env.example`, with these values:
    - `DJANGO_DEBUG=False`
    - `DJANGO_SECRET_KEY` set to a long random string. Generate one with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
    - `DJANGO_ALLOWED_HOSTS=yourusername.pythonanywhere.com`
    - `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`
3. Run `python manage.py migrate` and `python manage.py collectstatic`
4. On the Web tab, create a manual-configuration web app with the same Python version, then:
    - Set the virtualenv path to the project's `.venv` folder
    - In the WSGI configuration file, add the project folder to `sys.path` and set `DJANGO_SETTINGS_MODULE` to `proj3.settings`
    - Add a static files mapping from `/static/` to the project's `staticfiles` folder
5. Click Reload. After pulling new changes later, rerun step 3 if needed and click Reload again
