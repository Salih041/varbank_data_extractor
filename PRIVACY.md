# Privacy Policy — Variant Analysis Assistant

_Last updated: 2026-11-27_

Variant Analysis Assistant (formerly "Table Extractor") is a Chrome extension that helps users of Varbank 2.0 (`https://varbank.ccg.uni-koeln.de/varbank2/`) extract table data and, optionally, discuss it with an AI assistant. This policy explains what data the extension and its AI server handle.

## Data the extension accesses

- **Website content:** On Varbank 2.0 pages only, the extension reads the text of the data tables shown on the page, when you open the side panel and choose to list or extract tables. It does not run on any other website.
- **Your input:** chat messages you type, the patient's HPO terms you enter in the HPO and Disease tabs, your settings, and the AI access key you enter.

Varbank data may include health and genetic information about patients or samples. Treat it according to your institution's rules.

## How data is used and where it goes

- **Extraction and export** happen entirely in your browser. Downloaded or copied JSON goes only where you put it.
- **HPO phenotype filters** (the gene-level HPO tab and the disease-level Disease tab) run entirely in your browser. The patient's HPO terms are kept only in the panel's memory while it is open; they are not saved and not sent to any server. The only exception is when you choose **Add to chat**: the HPO result table (genes, variants, scores and the matched phenotype names) is then sent like any other attached table, together with the patient's HPO terms (codes and names) so the assistant knows the phenotype. HPO terms do not identify a person; they are shown in the send confirmation and are sent even when "Do not send sample name / ID columns" is on.
- **HPO data download:** the HPO and Disease tabs each download a public data package (Human Phenotype Ontology and HGNC gene names) from the Variant Analysis Assistant server. This request contains no personal or patient data; like any web request it reveals your IP address. The server keeps the IP address in memory for at most one hour for rate limiting; the hosting provider's (Google Cloud) standard request logs may also record it.
- **AI chat** (only if you have an access key and send a message):
  - Your message — and, only if you attached it, the extracted table data — is sent to the **Variant Analysis Assistant AI server** operated by the developer of this extension.
  - The server forwards the conversation to one AI provider to generate a reply: **Anthropic, PBC** (Claude) first; if it is unavailable, **Cloudflare, Inc.** (Workers AI) or **Groq, Inc.** as backups (all in the United States). The panel shows which provider answered. These providers state that data sent through their APIs is not used to train their models; their handling of the data is governed by their own terms and privacy policies.
  - When the assistant decides to search the web, only its short search terms are sent to **Tavily** (web search API). Table rows and identifiers are not put into search terms.
  - When the assistant looks up a variant's ClinVar classification, only the gene symbol, protein change, genomic position or ClinVar ID is sent to **NCBI** (U.S. National Library of Medicine). No patient or sample identifiers are sent.
  - When the assistant looks something up in the built-in Varbank guide, the search runs entirely on the Variant Analysis Assistant server with a local model; nothing is sent to a third party.
  - In Settings you can turn off sending table data, require a confirmation before every send, or exclude sample name / ID columns.
- **Never sent:** page URLs, cookies, Varbank login/session data, or any data from other websites.

## Data stored on the AI server

- The conversation (your messages, attached table data, the assistant's replies and search results) is stored on the server so the assistant can remember earlier messages in the same chat.
- It is linked only to a random install ID created by the extension — not to your name, e-mail or Varbank account.
- It is deleted when you delete the chat (or all chat history) in the extension, and automatically after at most **7 days**.
- Server logs contain only technical information (e.g. error types and request counts), never message contents or keys.

## Data stored on your device

Stored with `chrome.storage` in your browser profile only (not synced):
- your AI access key (or, if you choose, kept only until the browser closes) and a random install ID,
- settings and column preferences,
- the downloaded HPO data packages (public data, several MB each; this is why the extension asks for the `unlimitedStorage` permission),
- chat history including attached data (can be turned off and deleted at any time in Settings).

Removing the extension deletes this data from your device.

## What we do not do

- No analytics, tracking, advertising or remote code.
- No sale of data, and no transfer of data to third parties other than the AI requests to Anthropic, Cloudflare or Groq and the search terms sent to Tavily and the variant lookups sent to NCBI described above, made at your request.
- No use of data for purposes unrelated to the extension's single purpose.

## Contact

Questions about this policy: open an issue in the project's GitHub repository.
