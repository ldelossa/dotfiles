import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

/**
 * Also send copies through the terminal with OSC 52.
 *
 * Rex can show a Pi session running on another machine without setting SSH
 * variables, so Pi would only copy to that machine's clipboard. OSC 52 lets the
 * terminal write the copy to the clipboard of the Mac that is viewing the pane.
 * Locally, the terminal writes the same text to the same clipboard again.
 *
 * An explicit PI_CLIPBOARD_OSC52 from the environment, such as 0, wins.
 */
export default function clipboardOsc52(_pi: ExtensionAPI) {
	process.env.PI_CLIPBOARD_OSC52 ??= "1";
}
