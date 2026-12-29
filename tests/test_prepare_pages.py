"""Exercise independent updates using local tree objects, without a release branch."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_pages import compose, entries, git, verify


def tree(rows):
    return git("mktree", "-z", data=b"\0".join(rows.values()) + b"\0").decode().strip()


def folder(name, oid):
    return b"040000 tree " + oid.encode() + b"\t" + name


def blob(name, data):
    oid = git("hash-object", "-w", "--stdin", data=data).strip()
    return b"100644 blob " + oid + b"\t" + name


def apps(tree_id):
    return entries(tree_id + ":apps-website")


class PreparePagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old = blob(b"index.html", b"published")
        new = blob(b"index.html", b"draft")
        marker = blob(b".nojekyll", b"")
        live = {b"index.html": old, b".nojekyll": marker}
        draft = {b"index.html": new, b".nojekyll": marker}
        # Both apps lose a file on their next release.
        for name in (b"keytone", b"tekuteku", b"assets"):
            files = {b"index.html": old, b"removed.css": blob(b"removed.css", b"old")}
            live[name] = folder(name, tree(files))
            draft[name] = folder(name, tree({b"index.html": new}))
        cls.draft = tree(draft)
        old_ads = blob(b"app-ads.txt", b"google.com, pub-1111111111111111, DIRECT, f08c47fec0942fa0\n")
        new_ads = blob(b"app-ads.txt", b"google.com, pub-2222222222222222, DIRECT, f08c47fec0942fa0\n")
        old_config = blob(b"_config.yml", b'include: [".nojekyll"]\n')
        new_config = blob(b"_config.yml", b'include: [".nojekyll"]\n# updated\n')
        cls.live = tree({b"_config.yml": old_config, b"app-ads.txt": old_ads,
                         b"apps-website": folder(b"apps-website", tree(live))})
        cls.source = tree({b"apps": folder(b"apps", cls.draft), b"app-ads.txt": new_ads,
                           b"_config.yml": new_config, b"README.md": blob(b"README.md", b"private")})
        cls.full = tree({b"_config.yml": new_config, b"app-ads.txt": new_ads,
                         b"apps-website": folder(b"apps-website", cls.draft)})

    def test_isolation_deletion_and_repeat(self):
        for target in ("keytone", "tekuteku"):
            with self.subTest(target=target):
                result = compose(self.source, self.live, target)
                expected = apps(self.live)
                expected[target.encode()] = entries(self.draft)[target.encode()]
                self.assertEqual(apps(result), expected)
                root = entries(self.live)
                root[b"apps-website"] = folder(b"apps-website", tree(expected))
                self.assertEqual(entries(result), root)
                self.assertEqual(compose(self.source, result, target), result)

    def test_first_release_requires_all(self):
        for target in ("keytone", "tekuteku"):
            with self.assertRaises(SystemExit):
                compose(self.source, None, target)
        for live in (None, self.live, self.full):
            self.assertEqual(compose(self.source, live, "all"), self.full)

    def test_invalid_public_root(self):
        root = entries(self.live)
        for name, row in (
            (b"private.html", blob(b"private.html", b"private")),
            (b"app-ads.txt", blob(b"app-ads.txt", b"invalid")),
            (b"app-ads.txt", b"120000" + root[b"app-ads.txt"][6:]),
            (b"_config.yml", b"100755" + root[b"_config.yml"][6:]),
            (b"apps-website", blob(b"apps-website", b"invalid")),
        ):
            with self.subTest(row=row), self.assertRaises(SystemExit):
                verify(tree({**root, name: row}))

    def test_individual_release_requires_published_app(self):
        live_apps = apps(self.live)
        del live_apps[b"tekuteku"]
        root = entries(self.live)
        root[b"apps-website"] = folder(b"apps-website", tree(live_apps))
        with self.assertRaises(SystemExit):
            compose(self.source, tree(root), "tekuteku")

    def test_only_keytone_sitemap_is_allowed(self):
        for app, filename, allowed in (
            (b"keytone", b"sitemap.xml", True),
            (b"tekuteku", b"sitemap.xml", False),
            (b"keytone", b"other.xml", False),
        ):
            published = apps(self.live)
            published[app] = folder(app, tree({filename: blob(filename, b"<urlset/>")}))
            root = entries(self.live)
            root[b"apps-website"] = folder(b"apps-website", tree(published))
            with self.subTest(app=app, filename=filename), patch("prepare_pages.subprocess", wraps=subprocess) as process:
                # The fixture exercises file selection, not the contents of the synthetic site.
                process.run.return_value = None
                if allowed:
                    verify(tree(root))
                    process.run.assert_called_once()
                else:
                    with self.assertRaisesRegex(SystemExit, "公開対象外"):
                        verify(tree(root))
                    process.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
