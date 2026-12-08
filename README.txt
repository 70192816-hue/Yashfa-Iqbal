NEXORA EVENT WEBSITE

Run on Windows
  1. Install Python 3 from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
  2. Unzip this folder and double-click RUN.bat.
  3. The site opens at http://localhost:8080/
     Do not open public/index.html or admin.html directly; event data and
     registrations need the local server. If it is already running, RUN.bat
     opens the existing site.
  (Mac/Linux: python3 server.py)

Admin page: http://localhost:8080/admin
  User: admin      Password: in admin_password.txt (created on first run)

Edit before publishing
  content.json  event date, venue, modules, rules, workshops, seats, schedule,
                participant guide, judging information, awards note and FAQs.
                These are starter values. Confirm dates, venue, safety rules,
                scoring and awards with the organizers before publishing.
                Reload the site after editing modules. Restart the server after
                changing workshop capacity.

Files
  server.py     backend (web server + API)
  schema.sql    database tables (data is saved in nexora.db)
  public/       frontend (HTML, CSS, JavaScript, logo)

This runs on your own computer only. To put it on the internet you need a host
that runs Python, with HTTPS and spam protection added.
