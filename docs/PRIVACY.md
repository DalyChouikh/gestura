# Privacy

Yeddin uses your camera to see your hand. It collects nothing and sends nothing.

- **The camera's picture** is read in memory, only while the camera is on, to find your hand. It is thrown away right after. No picture and no video is ever saved or sent.
- **Nothing leaves your computer.** Yeddin has no account, no advertising and no statistics, and it never connects to the internet.
- **Before version 1.1.1**, when Yeddin was still called Gestura, this wasn't quite true. Google's MediaPipe, the library that finds the hand, told Google each time the camera had been used: its version, the system, for how long, how many pictures, and how fast. No picture and no hand position was in it, but Google sees the internet address that such a message comes from. Please update. Only if you run Yeddin from its source code does it still happen, because MediaPipe is then Google's own copy.
- **Send feedback**, in the settings, opens a page on GitHub in your browser, with Yeddin's version and the name of your system already written there. Nothing is sent unless you send it.
- **What it saves on your computer:** your settings, and a log with technical messages, such as which camera was opened and which errors came up. The log holds no pictures and stays with you, unless you decide to send it to me with a report.
- **What it controls:** the mouse, a few keys and the volume, only while control is on. It doesn't read what you type or what is on your screen.
- **Nobody else is involved.** Yeddin shares nothing with anyone, because it has nothing to share.

You can turn the camera off at any time with the stop button, or by quitting Yeddin. Removing the version from the Microsoft Store removes its settings and log too, unless another version was on that computer before. The other versions leave them in a folder you can delete: `%LOCALAPPDATA%\Yeddin` on Windows, `~/Library/Application Support/Yeddin` on a Mac, `~/.local/share/Yeddin` on Linux.

Questions? [Ask me on GitHub](https://github.com/DalyChouikh/yeddin/issues).

Mohamed Ali CHOUIKH, 25 December 2026
