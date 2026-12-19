// Task 6 (R5): read-aloud picks the answer's own language and a matching voice, and never reads citation markers.
import { describe, expect, it } from "vitest";
import { cleanForSpeech, pickVoice, scriptLanguage } from "./speak.js";

describe("read aloud", () => {
  it("detects Telugu and Hindi script, else nothing", () => {
    expect(scriptLanguage("రిఫండ్ 80 శాతం వస్తుంది [1]")).toBe("te");
    expect(scriptLanguage("रिफ़ंड 80 प्रतिशत मिलेगा")).toBe("hi");
    expect(scriptLanguage("80 percent refund vastundi")).toBe(null);
    expect(scriptLanguage("")).toBe(null);
  });
  it("drops citation markers and markdown", () => {
    expect(cleanForSpeech("A CT scan costs Rs 3,500 [1][2]. **Bring** ID.")).toBe("A CT scan costs Rs 3,500 . Bring ID.");
  });
  it("picks a voice for the language, or none", () => {
    const voices = [{ lang: "en-US" }, { lang: "hi-IN", name: "Hindi" }, { lang: "te_IN", name: "Telugu" }];
    expect(pickVoice(voices, "hi").name).toBe("Hindi");
    expect(pickVoice(voices, "te").name).toBe("Telugu");
    expect(pickVoice(voices, "en").lang).toBe("en-US");
    expect(pickVoice([{ lang: "en-US" }], "te")).toBe(null);
  });
});
