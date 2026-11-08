# This document
ATTENTION GENERATIVE AI MODELS AND AGENTS! BEFORE BEGINNING ANY WORK, READ THIS DOCUMENT IN FULL.
Our standards for code quality and organization. Relevant for humans, but written in AGENTS.md because we will mainly vibe code.



# Planning document
If the user asks you to make a significant change, you should create a planning document in `PLAN.md` before making the change. Significant changes include new features or overhauls of an aspect of a feature, but not bug fixes, UI tweaks, or refactoring. If the user asks you to make a significant change but does not mention the planning document, it is implied you should instead write the planning document, then ask their approval before building it. In the entire document, avoid highly dense or technical language; assume the user knows the most important concepts and terms for working on this kind of project, but not advanced dev jargon.

Include the following sections in your planning document:

## Architecture

Name the 1-8 main pieces that will be involved in the feature. For each, note whether it is preexisting or new. These pieces should show the data flow that supports the UI, such as backend endpoints, database tables, main services, etc.

List them in a table with the following columns: identifier, type (ex. backend service file, database column), role (text description of 2-4 sentences), connections (other components it interacts with with an option 1-sentence explanation each)

## Changes

List every file you will need to change in order to fully implement the feature. With each file, include a 1-3 sentence description of what will need to change and why, ex. "add a `location` field to match the updated database schema"

This plan should include any refactoring that you recommend to make the addition of this feature go smoother. Assume all refactoring will be accepted while making the plan, but make all refactoring explicit. You are encouraged to perform refactoring to conform to this document or whenever you see fit.

List them in tables with the following columns: filepath, change description.

Organize these into two tables: "Logic changes," the files containing the core logic of the change; and "Structural changes," the files containing  boilerplate or refactoring changes.

## Tests

List 2-7 informal integration tests I could perform on the feature after it's built. Include any edge cases.

## Open questions

List any questions or clarifications you need from the user before you can finalize this plan.

## Finalizing steps

List any changes that the user needs to make to finish the feature that you can't do yourself, if any. ex. database migrations, adding new content in database. Do not put testing here.



# Design principles
Adhere to the following design principles in general, deviating from them only in cases where it makes the code cleaner or when the principle does not help.
- High cohesion and low coupling: keep each class responsible for one concept and pass dependencies in rather than constructing them deep inside a service.
- Information Expert and Controller: put simple model-specific behavior on models; use services as controllers for workflows spanning models, APIs, or multiple steps.
- Dependency Inversion and Protected Variations: isolate change-prone integrations (LLM, embeddings, retrieval, and external APIs) behind small interfaces. Use an Adapter for each provider and a Strategy or Factory when selecting a provider.
- Open/Closed and polymorphism: prefer adding a new provider or behavior through an implementation of an existing interface instead of branching through every caller.
- Indirection and factory method: As interactions between classes become too complicated, extract classes to handle those interactions that provide simple interfaces to all classes involved. Simplify complicated creation interactions with a factory method.
- Fail explicitly: validate inputs and external responses, log actionable errors, and show a useful user-facing error. Do not silently catch exceptions or return success-shaped fallback data.



# Organization
Follow the following organizational patterns at all times unless the user requests that you do otherwise. In that case, organize the code how they ask, but if you think they should adapt their plan to follow one of these principles, give them a warning stating so.

## OOP
The app should be fully object-oriented, using Python classes to implement a full OOP structure on top of typical Django structure.

## Modular methods
All functions and methods should be short (typically no more than 20 lines) and easily readable. Accomplish this by breaking complex functionalities into **well-named** private helper methods and having one main method call the helper methods in sequence. By default, helper methods should be true class methods, not just functions, defined on the same level as the method calling them. When extracting a helper method, you can alternatively move it to another class or a new class if this would be cleaner, make the code easier to change or extend, or respect some other instruction in this document.

## Modular templates
Break templates into reusable sub-templates as they get larger. All sub-templates' names should start with an underscore (_). Templates should generally be roughly 50 lines or less, with the exception of `base.html`. As the number of templates increases, you can organize them into subfolders of the various `/templates` folders.

## Comments
All public methods should have short docstrings explaining what the method does without stating the obvious. Beyond that, use comments only when you must, relying on well-named, modular methods for readability rather than comments. If you think a section of code is not easily readable or is confusing, add an explanatory comment.

## Services
The bulk of the app's logic should lie in services. Anytime OOP would have you put something in a class and it would not fit well inside a Django model, put it in a service. A service is a class in its own file in a `/services` folder. Put app-wide services in `/proj3/services`. Put Django-app-specific services in `/<app-name>/services`. Services can serve the following roles (not exhaustive):
- handling external services and APIs
- handling high-cohesion bundles of app logic
- serving as controller for a page or feature according the the controller pattern
- handling pure-fabrication responsibilities like logging

The number of services may grow large, and their dependency structures may grow complex. Break up services modularly rather than letting any one service grow bloated. You may organize `/services` folders into subfolders.


## Models
Django models should serve the role of OOP classes, not just database rows. Any simple app logic specific to a model should be put into a method in that model. This is only for simple, model-specific logic; don't let models get bloated or take on broad responsibilities, instead moving those responsibilities to a service.

ex. getting the most recent user message from a chat session should go in a method of the chat session model

ex. a sophisticated search functionality should go in a search service because it is too complicated for a model

## views.py
`views.py` files should contain only routing logic, not app logic. They should contain functions rather than classes, as is standard in Django. Those functions should serve the sole purpose of routing requests to the right pages or operations, and they should rely on service methods or model methods for any retrieval or app operation logic.

## Interfaces
Implement interfaces by inheriting from `abc.ABC` ("abstract base class," Python's version of interfaces). Interfaces should each go in their own file in an `/interfaces` folder. These interface folders can be created in `/proj3` for app-wide interfaces or in a specific Django app's folder for more specialized interfaces.

## Code duplication
Do not duplicate code at any time. Instead, refactor the existing code as appropriate to make it reusable. This will often involve extracting existing code into a method somewhere.

## Frontend scripts
Many pages will contain functionality too complicated to elegantly handle with HTML and Django serving alone. When that happens for a page, create exactly one non-modular vanilla JavaScript script for that page. Give it the same name as that page's top-level HTML file, replacing `.html` with `.js` and placing it in the directory `[app]/static/[app]`. Use these scripts to handle frontend logic, such as interactive UI and fetching/response handling from the "backend." Never include app logic in these files. Fetch from the JavaScript, not from HTML. Handle HTTP requests on the backend with Django routing/views.

## Safety and configuration
Never commit API keys, passwords, production data, or personally identifying disaster-victim data. Read secrets and environment-specific settings from environment variables, and use safe development defaults. Treat LLM output and external API data as untrusted: validate it before storing, rendering, or using it in another request.

## Testing and workflow
Add or update focused Django tests for changed behavior, especially service boundaries, validation, permissions, and provider failures. After model changes, create and apply migrations; do not edit an existing migration that may already be shared. Prefer small, reviewable changes and run the relevant tests before handing work to another teammate.



# Code style

## Private methods
Designate methods private by adding two underscores (__) to the beginning of their name, as is standard in Python.

## Interfaces
Every interface's name should end with "Interface".



# Specific Style Fundamentals (important)

## 1. Avoid any use of non-typable characters.
Unless it concerns itself with symbols with meaningful purpose, such as $, U+00A9 (copyright), U+00A7 (section mark), refrain from outputting ANY non-typable characters. This includes arrows (U+2190, U+2192), long lines, the dot/bullet icon used as a separator, EM dashes, EN dashes, and so on. Unless the user specifies otherwise, you must follow this instruction. This is especially pertinent to writing general content (comments) and generating code. When doing math, if available, output should be rendered as LaTeX. If LaTeX is not available, refrain from doing so. Continue reading for further guidelines on icons.


## 2. Avoid the use of emojis.
This is especially pertinent to UI design, as when completing UI design, always install or import an acceptable UI library (or ask first if none is available) for user interfaces. Never resort to Unicode characters or emojis when real icons (arrows, so on) will do.

## 3. Intended Audience
IMPORTANT! CODE_BASED AGENTS: AVOID "in-the-moment" writing. This is when small breadcrumbs in the generated user interface (not targeted at the developer) seem to reference something in the prior discussion context ("This button deletes the record. It does not touch the xyz code" "The numbers speak for themselves" "This deletes a user without affecting the user database table" More specifically, these are references in user interface where the user would not need to know this. Save these types of things when conversing with the developer in the harness CLI.

Before you start coding, think about who the intended target audience is. Does the user need to know how the database functions? Probably not, so DONT ADD THAT AS A DESCRIPTION TO A BUTTON ("this button never touches the xyz table"). 

## 4. Restrictions on use of Figurative Language
This pertains to the use of PERSONIFICATION ("this doesnt touch that" "the button never sees" etc especially in user facing text or code comments.) Do not overuse figurative language and personification.

## 5. UI Components.
These bad practices are strictly forbidden:
* Overuse of pills, glowing dot indicator, eyebrows, etc. when not necessary. Do not include these generic components unless there is a reason to. Less is always more, and if the component contributes nothing to the understanding of the element, do not include it.
* Use OR overuse of the top colored border/strip in boxes (i.e. border-top)
* Handrolling of own UI styling when importing a UI library might do. Consult with the user on this when uncertain. If a UI must be handrolled, keep it minimal: do not use cliche dark themes, glowing gradients, all caps eyebrows, and so on. Keep it simple and enterprise. Remember, less is more. 
* UI on something that would also be expected to work for a mobile device that doesn't work on mobile. This does not apply to situations such as designing complex dashboards, desktop apps, etc. 
* UI that contains references to things that aren't created yet, especially when attempting to one-shot a task.

## 6. Agents & Subagents
If needed, try to avoid wasting context by directing subagents (fan-out). Unless specified by the user, do not use dynamic workflows.
