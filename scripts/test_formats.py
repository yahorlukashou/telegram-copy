"""Local verification for the Telegram Postbox encoder. No clipboard access."""
import json
from pathlib import Path
import tempfile
import unittest
from build import encode, inputs, prepare
from verify import decode_run, unpack, verify
from portable import markup, render, markdown
import android
import card


class PortableCopy(unittest.TestCase):
    def test_mobile_styles_and_link(self):
        url = 'https://example.org/a?x=1&b=2'
        self.assertEqual(markup([{"text":"☕", "bold": True, "url":url},
                                 {"text":"here", "italic": True, "url":url},
                                 {"text":"\n\n"}, {"text":"then", "strikethrough": True},
                                 {"text":"now", "spoiler": True}]),
                         '<a href="https://example.org/a?x=1&amp;b=2"><b>☕</b><i>here</i></a>'
                         '<br><br><s>then</s><span class="tg-spoiler" data-entity-type="MessageEntitySpoiler">'
                         '<spoiler>now</spoiler></span>')

    def test_blocks_and_labels(self):
        self.assertEqual(markup([{"text":"a", "quote":True, "collapsed":True},
                                 {"text":"b", "quote":True, "collapsed":True, "bold":True},
                                 {"text":"\n"}, {"text":"x < y", "pre":True, "language":"python"},
                                 {"text":"+", "code":True}, {"text":"T", "date":1798761600},
                                 {"text":"User", "mention":123}]),
                         '<blockquote data-collapsed="true">a<b>b</b></blockquote><br>'
                         '<pre language="python" data-language="python">x &lt; y</pre><code>+</code>TUser')

    def test_ios_alternative(self):
        parts = [{"text":"Hello","bold":True,"url":"https://example.org/a"},
                 {"text":"\n\n"}, {"text":"one", "italic":True}, {"text":" + "},
                 {"text":"two", "strikethrough":True}]
        self.assertEqual(markdown(parts),'[**Hello**](https://example.org/a)\n\n*one* + ~~two~~')
        self.assertNotIn('Copy Markdown',render(parts,'en'))
        self.assertNotIn('data-alternate',render([{"text":"private","spoiler":True}], 'en'))
        self.assertEqual(markdown([{"text":"a\nb","quote":True}]),"> a\n> b")
        self.assertEqual(android.render(parts,'ru'),render(parts,'ru'))

    def test_portable_offline_photo(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"sample.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
            page = render([{"text":"caption"}],"en",True,True,path)
            self.assertNotIn("Copy Image",page)
            self.assertNotIn('"image/png":png()',page)
            self.assertIn("Copy Caption",page)
            self.assertEqual(page.count("<article"),1)
            self.assertEqual(page.count('<button class="btn btn-primary"'),1)
            self.assertNotIn("<select",page)
            image_page = render([],"ru",True,True,path)
            self.assertIn("Copy Image",image_page)
            self.assertNotIn("Copy Caption",image_page)
            self.assertIn("data:image/png;base64,",page)
            self.assertNotIn(str(path),page)
            self.assertNotIn("<article",render([],"ru",True,True,path))
            with self.assertRaises(ValueError):
                render([{"text":"x"}],"en",True,False,path)
            path.write_bytes(b"<script>alert()</script>")
            with self.assertRaises(ValueError):
                render([],"ru",True,True,path)

    def test_untrusted_text_never_replaces_template(self):
        frag = render([{"text":'POSTBODY LOCALE MARKDOWNTEXT IMAGEURL POSTID "><img src=x>'}], 'en')
        self.assertIn('POSTBODY LOCALE MARKDOWNTEXT IMAGEURL POSTID',frag)
        self.assertNotIn('<img src=x>',frag)

    def test_never_inject_html(self):
        frag = render([{"text":"</article><script>alert()</script>&POSTID"}], "ru")
        self.assertEqual(frag.count("<script>"), 1)
        self.assertIn("&lt;script&gt;alert()&lt;/script&gt;&amp;POSTID", frag)
        self.assertNotIn("navigator.clipboard.read", frag)
        self.assertNotIn("127.0.0.1", frag)
        with self.assertRaises(ValueError):
            render([{"text":"a","url":"javascript:test"}], "ru")

    def test_unique_payload_per_post(self):
        import re
        from html import unescape
        def content(page):
            match = re.search(r'<section id="([^"]*)"[^>]*data-original="([^"]*)"',page)
            return match[1], unescape(match[2])
        short = "One\ntwo\nthree"
        full = short + "\n\n" + "🧪"*490 + "\n✓ END"
        with tempfile.TemporaryDirectory() as work:
            photo = Path(work)/"sample.png"
            photo.write_bytes(b"\x89PNG\r\n\x1a\nfirst")
            def generate(text):
                return content(render([{"text":text,"bold":True}],"en",True,True,photo))
            previous, a = generate(short)
            current, b = generate(full)
            photo.write_bytes(b"\x89PNG\r\n\x1a\nsecond")
            replaced, c = generate(full)
            self.assertEqual((a,b,c),(short,full,full))
            self.assertEqual(len({previous,current,replaced}),3)

    def test_text_preview_has_one_action_row_and_no_share(self):
        parts = [{"text":"🌕 Test","bold":True,"url":"https://example.org/"},
                 {"text":"\n\n✓ END","underline":True}]
        from html import unescape
        import re
        for standalone in (False, True):
            page = render(parts,"ru",standalone=standalone)
            self.assertEqual(page.count("<button "),1)
            self.assertEqual(page.count("<article "),1)
            self.assertLess(page.index(">Copy for Telegram</button>"),page.index("<article "))
            self.assertNotIn('data-action="send"',page)
            self.assertNotIn("Mac · Copy",page)
            self.assertNotIn("t.me/share",page)
            self.assertNotIn('data-post=',page)
            for value in ("<img ", "navigator.share", "navigator.canShare", "document.currentScript", "Copy Image", "Copy Caption"):
                self.assertNotIn(value, page)
            original = unescape(re.search(r'data-original="([^"]*)"',page)[1])
            text, runs = prepare(parts)
            self.assertEqual(original, text)
            verify(encode(text,runs), original, runs)

    def test_no_prompt_action(self):
        for lang in ("ru", "en"):
            page=render([{"text":"Headline", "bold":True}],lang)
            script=page.split("<script>")[1]
            for token in ("window.openai", "sendFollowUpMessage", "prompt(", "requestMac", "confirm(", "fetch(", "postMessage(", "t.me/share"):
                self.assertNotIn(token,script)
            self.assertNotIn('data-action="send"',page)
            self.assertIn('await copyHere()',script)
            self.assertIn('navigator.clipboard.write',script)

    def test_android_copy_order(self):
        parts = [{"text":"Hello","bold":True,"url":"https://example.org/"}]
        for options in ({}, {"paired":True}, {"native_row":True}, {"standalone":True}):
            page = render(parts,"ru",**options)
            script = page.split("<script>")[1]
            self.assertIn('android ? {"text/html":markup,"text/plain":plain}',script)
            first = script.index('if(android&&copySelection("rich"))return "selection";')
            self.assertLess(first,script.index("await navigator.clipboard.write"))
            self.assertIn('if(mobileApple&&copySelection("native"))',script)
            self.assertEqual(script.count("Object.entries(formats)"),2)

    def test_paired_phone_control_uses_one_exact_payload(self):
        parts = [{"text":"♒️ Пример", "bold":True, "url":"https://example.org/"},
                 {"text":"\n\nCOPYLABEL POSTBODY POSTLAYOUT ARTICLEVISIBILITY"}]
        page = render(parts,"ru",paired=True)
        self.assertIn('data-layout="paired"', page)
        self.assertIn('<article dir="auto" hidden>'+markup(parts)+'</article>', page)
        self.assertEqual(page.count("<button "),1)
        self.assertNotIn('data-action="send"',page)
        self.assertNotIn('sendFollowUpMessage',page)
        self.assertNotIn('navigator.clipboard.read',page)
        self.assertNotIn('.app)',page)
        self.assertNotIn('visualize',page)
        self.assertNotEqual(render(parts,"ru").split('"')[1],page.split('"')[1])
        with self.assertRaises(ValueError):
            render(parts,"ru",standalone=True,paired=True)

    def test_wrong_mac_pair_stops_before_writing_preview(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as work:
            src = Path(work)/"sample.json"
            out = Path(work)/"preview.html"
            src.write_text(json.dumps({"segments":[{"text":"new"}]}))
            with patch.object(card,"verify_pair",return_value=[{"text":"old"}]):
                with self.assertRaisesRegex(ValueError,"different"):
                    card.create(src,out,"ru",paired=True,reuse="a"*32)
            self.assertFalse(out.exists())

    def test_default_delivery_includes_mac_and_mobile_together(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        parts = [{"text":"Bold", "bold":True}, {"text":"\n"}, {"text":"Italic", "italic":True}]
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            src=folder/"sample.json"
            out=folder/"format-example.html"
            src.write_text(json.dumps({"segments":parts}))
            key="a"*32
            printed=StringIO()
            with patch.object(card,"verify_pair",return_value=parts) as verify_pair, redirect_stdout(printed):
                card.create(src,out,"ru",reuse=key)
            verify_pair.assert_called_once_with(folder/("telegram-"+key),key,True)
            actions, blank, ref=printed.getvalue().splitlines()
            self.assertEqual(actions,"**Mac**　"+card.direct_links(folder/("telegram-"+key)))
            self.assertEqual(blank,"")
            self.assertEqual(ref,"\ue200visualize\ue202"+json.dumps({"path":str(out)},separators=(",",":"))+"\ue201")
            html=out.read_text()
            self.assertIn('data-layout="native-row"',html)
            self.assertEqual(html.count('<article dir="auto">'+markup(parts)+'</article>'),1)
            self.assertEqual(html.count('>Copy for Telegram</button>'),1)
            self.assertNotIn('.app)',html)

    def test_direct_links_are_native_only(self):
        import re
        from urllib.parse import unquote
        folder=Path("/example path/one (draft) #1")
        links=card.direct_links(folder)
        self.assertEqual(links.count("[**Copy**]"),1)
        self.assertEqual(links.count("[**Send**]"),1)
        self.assertEqual(links.splitlines(),[links])
        self.assertEqual([unquote(p) for p in re.findall(r'\]\(([^)]+)\)',links)],
                         [str(folder/name) for name in card.APPLICATIONS])
        self.assertNotIn("://",links)

    def test_action_pair_rejects_replaced_files_before_execution(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"actions"
            for name in card.APPLICATIONS:
                (folder/name).mkdir(parents=True)
                (folder/name/"payload").write_text("ok")
            key=card.post_key(folder)
            (folder/card.APPLICATIONS[0]/"payload").write_text("changed")
            self.assertNotEqual(card.post_key(folder),key)
            with self.assertRaises(ValueError):
                card.verify_pair(folder,key,False)
            with self.assertRaises(ValueError):
                card.verified_links(Path(work),"../bad")

    def test_mobile_file(self):
        page = render([{"text":"a"}], "ru", caption=True, standalone=True)
        self.assertIn("Copy Caption",page)
        self.assertIn("default-src 'none'",page)
        self.assertNotIn("POSTBODY",page)
        self.assertNotIn("Copy for Telegram", page)


class Formats(unittest.TestCase):
    def test_native_record_from_mac(self):
        # Native record with a neutral 20-byte URL in the link field.
        url = "https://example.org/"
        expected = bytes.fromhex(
            "0174040a000000416c70686120626574610273300000000000027331000a000000"
            "03742e61080100000032cd37de40000000057374617274000000000003656e64000a000000"
            "095f72617756616c756500050000000375726c0414000000"
        ) + url.encode() + bytes.fromhex("04742e61650600000000")
        self.assertEqual(encode(*prepare([{"text": "Alpha beta", "url": url}])), expected)

    def test_all_attributes(self):
        parts = [
            {"text":"👩🏽‍💻", "bold":True, "italic":True, "underline":True,
             "strikethrough":True, "spoiler":True, "url":"https://example.com/"},
            {"text":"\n"}, {"text":"π", "code":True}, {"text":"\n"},
            {"text":"a\nb", "pre":True, "language":"c++"}, {"text":"\n"},
            {"text":"Ц", "quote":True, "collapsed":True},
            {"text":"итата", "quote":True, "italic":True, "collapsed":True},
            {"text":"\n"}, {"text":"U", "mention":2**32+7},
            {"text":"😄", "customEmoji":2**54+1}, {"text":"T", "date":1798761600},
        ]
        text, runs = prepare(parts)
        data = encode(text, runs)
        decoded = [decode_run(item) for item in unpack(data)["t.a"]]
        self.assertEqual({r[2] for r in decoded}, set(range(12)))
        self.assertIn((0, 7, 5, "https://example.com/"), decoded)
        self.assertIn((8, 9, 4, None), decoded)
        self.assertIn((10, 13, 2, "c++"), decoded)
        self.assertIn((14, 20, 10, True), decoded)
        self.assertIn((21, 22, 3, 2**32+7), decoded)
        self.assertIn((22, 24, 9, 2**54+1), decoded)
        self.assertIn((24, 25, 11, 1798761600), decoded)
        verify(data, text, runs)

    def test_split_runs_and_different_metadata(self):
        verify(encode("🇪🇸a", [(0, 4, 0, None), (4, 5, 0, None)]), "🇪🇸a", [(0, 5, 0, None)])
        for k, expected, actual in [(1,None,None),(2,"go","js"),(3,123,456),(5,"a","b"),
                                     (9,123,456),(10,True,False),(11,123,456)]:
            data = encode("ab", [(0, 2, k, actual)])
            with self.assertRaises(ValueError):
                verify(data, "ab", [(0, 1 if k==1 else 2, k, expected)])

    def test_plain_and_rejection(self):
        text, runs = prepare([{"text":"😊"*2048}])
        verify(encode(text,runs),text,runs)
        for part in [{"text":"😊"*2049}, {"text":""}, {"text":"a","italic":1},
                     {"text":"x","url":"javascript:test"}, {"text":"x","url":"https://x:y@example.org"},
                     {"text":"x","code":True,"bold":True}, {"text":"x","pre":True,"code":True},
                     {"text":"x","collapsed":True}, {"text":"x","language":"python"},
                     {"text":"x","date":False}, {"text":"x","mention":2**63},
                     {"text":"x","customEmoji":-1}, {"text":"x","unknown":True}]:
            with self.subTest(part=list(part)), self.assertRaises(ValueError):
                prepare([part])


class Photos(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.post = self.root / "post.json"
        self.photo = self.root / "hero.png"
        self.photo.write_bytes(b"fixture for input checks only")

    def read(self, doc, *args):
        self.post.write_text(json.dumps(doc))
        return inputs(self.post, *args)

    def test_caption(self):
        parts = [{"text":"☕️", "bold": True, "url":"https://example.org/"}]
        doc = {"segments":parts, "image":"hero.png"}
        result = self.read(doc)
        self.assertEqual(result[1:3], prepare(parts))
        self.assertEqual(result[3], self.photo.resolve())
        self.assertEqual(self.read({"segments":parts}, self.photo)[1:3], result[1:3])
        self.assertEqual(self.read({"image":"hero.png"})[1:3], ("", []))

    def test_caption_guard(self):
        doc = {"segments":[{"text":"😄"*512}], "image":"hero.png"}
        self.assertEqual(self.read(doc)[1], "😄"*512)
        doc["segments"][0]["text"] += "a"
        with self.assertRaises(ValueError):
            self.read(doc)
        self.assertEqual(self.read(doc,None,2048)[1], "😄"*512+"a")
        doc["segments"][0]["text"] = "x"*2049
        with self.assertRaises(ValueError):
            self.read(doc,None,2048)
        del doc["image"]
        self.assertEqual(len(self.read(doc)[1]), 2049)

    def test_explicit_caption_lengths(self):
        from html import unescape
        import re
        for n in (1024,2048,4096):
            parts=[{"text":'☕ "&"\n',"bold":True},{"text":"x"*(n-10)},{"text":"\nEND","italic":True}]
            text=self.read({"segments":parts,"image":"hero.png"},None,n)[1]
            self.assertEqual(len(text),n)
            self.assertEqual(unescape(re.search(r'data-original="([^"]*)"',render(parts,"ru",True))[1]),text)
            parts[-1]["text"]+="!"
            with self.assertRaises(ValueError):
                self.read({"segments":parts,"image":"hero.png"},None,n)

    def test_bad_path_and_sources(self):
        for bad in ["", "missing.png", ".", "../hero.png", str(self.photo.resolve()),
                    ["hero.png"], None, "https://example.org/image.png"]:
            with self.assertRaises(ValueError):
                self.read({"image":bad})
        with self.assertRaises(ValueError):
            self.read({"image":"hero.png"},self.photo)
        with self.assertRaises(ValueError):
            self.read({"segments":[]})
        self.photo.write_bytes(b"")
        with self.assertRaises(ValueError):
            self.read({"image":"hero.png"})


if __name__ == "__main__":
    unittest.main()
