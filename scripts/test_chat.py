"""Quick script to test the chat endpoint."""
import re
import sys
import urllib.parse
import urllib.request

messages = sys.argv[1:] or ["list collections in complyr_test"]

for msg in messages:
    print(f"\n>>> {msg}")
    data = urllib.parse.urlencode({"message": msg}).encode()
    try:
        r = urllib.request.urlopen(
            "http://localhost:8080/chat", data=data, timeout=90
        )
        body = r.read().decode()
        m = re.search(
            r'<div class="msg agent">(.*?)</div>', body, re.DOTALL
        )
        if m:
            text = m.group(1).replace("<br>", "\n")
            # Strip HTML tags for readability
            text = re.sub(r"<[^>]+>", "", text)
            print(text)
        else:
            print("(no agent response in body)")
            print(body[:500])
    except Exception as e:
        print(f"Error: {e}")
