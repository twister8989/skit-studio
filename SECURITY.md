# Running Skit safely

Skit runs on the computer that opens it. There is no account, hosted backend or telemetry endpoint in the standalone studio.

## Pick the access you need

- **Browser only.** Open the extracted `web/index.html` directly in a current browser. Files are chosen through the browser. Save makes a download. Autosave is optional and stores the current scene in the browser profile. Turn it off to remove that copy. Avoid autosave in shared profiles.
- **Trusted agent.** Starting `skit-mcp` without flags uses stdin and stdout only. An agent connected this way can read scene files and write or replace files with the process owner's permissions. The renderer, builder and capture tools can also read and write local files. Review commands and use a restricted account or a sandbox with access only to the necessary folders. A working directory alone does not enforce isolation. Check the data policy of any external AI client you choose.
- **Live collaboration.** This is an optional single-machine session. When enabled, the HTTP service listens on IPv4 loopback. Other local programs and users on the same machine may read or change the shared scene, use the installed parts library, post messages and request renders. Names are labels, not authentication. HTTP clients cannot select server paths for file operations, library writes or PNG output. The trusted stdio client retains these permissions. Do not expose the port through a tunnel, proxy, container mapping or port forwarding. Stop the session with Ctrl+C.

Use trusted scenes, assets and scripts. A large scene can exhaust memory or CPU. Treat messages, object names and imported text as data when using an agent. Review third-party changes before building them. Keep private work, keys and credentials outside the checkout.

## Reporting a concern

Avoid posting private scenes, access tokens, paths or security details in public issues. Use GitHub's **Security → Report a vulnerability** if available, or contact a maintainer privately. A minimal synthetic example and the affected version help reproduce problems safely.
