# Release Notes

<!-- English version of RELEASE_NOTES.md, shown when the app is switched to English. Keep the versions of both files the same. -->

## Summary

quackflow-F14 extracts values from PDF documents. Users define which values to look for (variables), save these settings as a profile per customer, upload PDFs or ZIP archives and get a results table, the passages found highlighted in orange in the PDF, and an Excel export. Extraction runs through an AI model on the internal infrastructure or without AI using search patterns (regular expressions). Tables with several line items are read row by row. The application consists of a web app and a microservice for PDFs and is run as Docker images in Kubernetes using Helm and Argo CD. There is no connection to a public cloud.

## Features as user stories

### Uploading documents
- As a user I want to upload several PDFs at once by drag and drop or by clicking, so that I can evaluate many documents in one go.
- As a user I want to upload ZIP archives from which the PDFs are unpacked automatically (also from subfolders and ZIPs within the ZIP), so that I do not have to unpack collected files first.
- As a user I want to learn which files in the archive were skipped and why (not a PDF, too large, password-protected), so that nothing is missing without my noticing.
- As a user I want the documents to be processed one after the other and to see the progress for each document, so that the AI is not overloaded and I know what is still running.
- As a user I want to be told when a PDF contains no text (e.g. scanned), so that I know why nothing was found.

### Defining variables
- As a user I want to create, change and delete variables with a name and a type (text, alphanumeric, number, date, yes/no), so that I get exactly the values I need.
- As a user I want to store a hint for the AI for each variable (e.g. “net, not gross”), so that the AI picks the right value.
- As a user I want to mark a variable as “per item”, so that every row of a table (e.g. service category, quantity, unit price) is read as its own result row, while values such as the call-off number appear in every row.
- As a user I want to mark a variable as “multiple”, so that several values of a document (e.g. project IDs) are assigned to all line items and I can filter by every combination.
- As a user I want to optionally specify a search pattern (regular expression) for each variable, so that values are found reliably even without AI.
- As a user I want types to be normalised automatically (dates as DD.MM.YYYY, numbers with a decimal comma or point, identifiers without spaces in capital letters), so that the results are comparable.
- As a user I want all documents already uploaded to be evaluated again after I change the variables, so that the table and the variables always match.
- As a user I want variables and system prompt to be saved permanently for my browser, so that I do not change the settings of someone who is evaluating other documents at the same time.

### Extraction profiles
- As a user I want to save variables and system prompt as a profile with customer, name, description, author, date and tested LLM, so that I can reuse them for the same kind of PDF.
- As a user I want to search the saved profiles of all colleagues by customer, name or variable and load them, so that I quickly find the right settings for my PDFs.
- As a user I want to start with empty variables and the default prompt using “+ New profile” and to be warned if unsaved settings would be lost, so that I can create a profile cleanly from scratch.
- As a subject-matter owner I want every change to a profile to create a new version and older versions to stay loadable, so that it is clear what has changed for each customer and profile.
- As a user I want to be told when a profile was tested with a different LLM than the one currently running, so that I check the results especially carefully.
- As a subject-matter owner I want to archive and restore profiles that are no longer needed, so that the list stays tidy and nothing is lost.

### Controlling the AI
- As a subject-matter owner I want to edit the system prompt and reset it to the default, so that I can explain the peculiarities of a type of document to the AI.
- As a subject-matter owner I want the app itself to always specify and enforce the answer format that matches the variables, so that a custom prompt does not upset the results table.
- As a user I want to choose between “Automatic”, “AI” and “No AI”, so that I use AI, search patterns or both depending on the situation; the browser should remember the choice.
- As a user I want values that the AI does not find in “Automatic” mode to be filled in by search pattern, and the app to switch entirely to search patterns if the AI fails, so that I still get a result.
- As a user I want understandable messages when the AI finds nothing, returns a wrong format or the text was shortened for the model, so that I recognise the cause.
- As operations I want to connect any OpenAI-compatible model in the internal network (e.g. Ollama or vLLM) using environment variables or Helm values, so that no data leaves the organisation.
- As a user I want to see a status message at the top saying whether the PDF service and the AI are reachable and the model is available, so that I notice faults immediately.

### Checking and exporting results
- As a user I want to see a results table with my variables as columns and one row per document, per line item or per combination, so that I have all values at a glance.
- As a user I want to see the page count, number of line items, status, method used and notes for each document, so that I can judge the quality.
- As a user I want to click a document in the table and see the PDF on the right with the values found highlighted in orange (also across table cells wrapped over several lines), so that I can quickly check every value at its source.
- As a user I want to see in the table which values were highlighted in the PDF, so that I know where to look more closely.
- As a user I want to export all results as an Excel file, with real date values, identifiers as text, one row per line item and a second sheet with the variable definitions, so that I can continue working and trace how the values were read.
- As a user I want to clear the list of results, so that I can start with a new batch.

### User interface
- As a user I want a tidy interface with collapsible sections (variables, system prompt, upload PDF), the results table on the left and the PDF view on the right, so that I can work without detours.
- As a user I want a family of ducks with the flag “extraktion ongoing” to walk across the screen while the AI is reading a document, so that I see at a glance that extraction is still running and can keep working.
- As a user I want to switch between a light and a dark colour scheme that the browser remembers, so that the display suits my surroundings.
- As a user I want to read an introduction to purpose, limits and security classification at the top, so that I know what I may use the application for.
- As a user I want to see the version number in the header and open these release notes with the info icon, so that I know which version is running and what has changed.
- As a subject-matter owner I want to adjust colours, font sizes and spacing in one central place (theme.css), so that the look can be changed without programming skills.

### Operations and security
- As operations I want to receive the application as two Docker images (app and PDF service) that are built automatically on every merge and published on Docker Hub, so that updates are available without manual work.
- As operations I want a Helm chart with Argo CD integration that picks up the new image tag automatically (GitOps), so that every change arrives in the cluster traceably.
- As operations I want the app to run under a subpath behind a proxy as well, so that it fits into existing portals.
- As operations I want credentials to be kept in a Kubernetes secret, containers to run without root rights and settings to be stored on a persistent volume, so that operation is secure and stable.
- As operations I want to optionally switch on tracing with Langfuse, with the option of hiding document contents, so that I can analyse run times and errors without disclosing content.
- As operations I want size limits for uploads and archives, so that oversized or manipulated files do not bring the service down.
- As information security I want a software bill of materials (SBOM) of the Python packages and the Docker images, so that dependencies and licences can be checked.
- As development I want automatic tests for the app and the PDF service that run on every push, so that changes do not break anything.

## Versions

### 1.18.0
- Hints for the variables and descriptions and notes of the profiles are now available in German and English: whoever changes a text in one language overwrites the other version. Your own language model translates in the background and catches up on what is left over without a connection
- During extraction the AI still receives exactly the wording someone wrote
- Under “Translations”, every translation is listed with source, direction, time, model, prompt version and, for profiles, the person

### 1.17.0
- The whole app is now available in English as well: the button “EN” or “DE” at the top right switches the language, and the browser remembers the choice

### 1.16.3
- A notice at the top of every page now says that quackflow-F14 is a prototype and that user-centred tests are under way

### 1.16.2
- Python packages of the app and the PDF service updated, including the libraries for reading and highlighting PDFs. Nothing changes in how the app is used

### 1.16.1
- Security: the Docker images are now based on Docker Hardened Images. They contain neither a shell nor a package manager and run without root rights. Nothing changes in how the app is used

### 1.16.0
This release brings two new features: settings can be saved as extraction profiles per customer, managed with versions and loaded to match the PDF. And while the AI is reading, a family of ducks on the screen shows that extraction is running.

- Extraction profiles: save variables and system prompt per customer under a name and load them to match the PDF, with description, author, date and the LLM the profile was tested with. If a different LLM is currently running, a notice appears
- “+ New profile” starts with empty variables and the default prompt. If unsaved settings would be lost, the app warns you first
- Versions: changes to a profile are saved as the next version, older ones are kept and can be loaded. The differences from the previous version are shown
- Profiles are visible to everyone, grouped by customer and searchable. They are archived instead of deleted
- Ducks: when nothing is running, the ducklings sit side by side on the status message. As soon as the AI reads a document, they get up and walk across the screen with the flag “extraktion ongoing”, then they come back. The app can be used as normal in the meantime. Anyone who has reduced motion in the operating system sees the ducklings stay seated and show the flag during the run
- Changed: variables and system prompt now apply per browser instead of to everyone. The previous shared settings are the starting value. Settings are shared through profiles
- Changed: variables and system prompt are now under the heading “Configure profile”

### 1.15.0
- “Multiple” variables: several values per document that all apply to every line item (e.g. several project IDs for all service categories). Table and Excel show one row per combination
- Instead of the “per item” checkbox, each variable now has the choice “once”, “multiple” or “per item”. Saved variables are converted automatically
- “Multiple” also works without AI: the search pattern takes all different matches, and for identifiers, numbers and dates also from lists such as “P-100, P-200 and P-300”

### 1.14.0
- If the AI server denies access, the app shows whether no API key arrived or an existing one is rejected, with hints about typical mistakes. The key itself is never shown
- Spaces, line breaks, quotation marks and “Bearer” around the API key are removed automatically

### 1.13.0
- Certificate checking for the AI connection has the same name as in firefly-ARC: LLM_VERIFY_TLS, or llm.verifyTls in the chart (the previous names still work)
- Understandable message when the certificate of the AI server is not trusted

### 1.12.0
- Code tidied up and split into smaller modules, automatic tests for app and extractor
- Regex: IBANs with spaces are recognised completely

### 1.11.0
- The info icon next to the version number shows these release notes

### 1.10.0
- The AI connection now comes only from the .env file, the section in the interface has been removed
- The columns of the results table are always the defined variables

### 1.9.2
- Duck as favicon

### 1.9.1
- Results table on the left next to the PDF view again

### 1.9.0
- “Per item” variables: all rows of a table are read, one result row per line item
- Hint for the AI per variable, more detailed default system prompt
- Better highlighting in the PDF (wrapped table cells, 687,00 and 687.00)
- Version number in the header
