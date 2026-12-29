"""Prepare a GitHub Pages tree locally. No branch changes or network access."""
from argparse import ArgumentParser
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PAGES = "refs/remotes/origin/gh-pages"
SITE = b"apps-website"
ROOT_FILES = (b"_config.yml", b"app-ads.txt")


def git(*args, data=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, input=data)


def entries(tree):
    return {line.split(b"\t", 1)[1]: line
            for line in git("ls-tree", "-z", tree).split(b"\0") if line}


def write_tree(rows):
    return git("mktree", "-z", data=b"\0".join(rows.values()) + b"\0").decode().strip()


def required(rows, name, prefix=b"100644 blob "):
    row = rows.get(name, b"")
    if not row.startswith(prefix):
        raise SystemExit(f"公開に必要な項目がないか、種類が不正です {name.decode()}")
    return row


def directory(rows, name):
    return required(rows, name, b"040000 tree ").split()[2].decode()


def compose(source, live, target):
    if not live and target != "all":
        raise SystemExit("公開版がありません。初回は all、公開済みなら git fetch origin gh-pages を実行してください。")
    source_root = entries(source)
    site = directory(source_root, b"apps")
    if target == "all":
        root = {name: required(source_root, name) for name in ROOT_FILES}
    else:
        # Preserve the published settings, ads, catalog and other apps verbatim.
        root = entries(live)
        published = entries(directory(root, SITE))
        key = target.encode()
        directory(published, key)
        published[key] = required(entries(site), key, b"040000 tree ")
        site = write_tree(published)
    root[SITE] = b"040000 tree " + site.encode() + b"\t" + SITE
    return write_tree(root)


def verify(tree, *, allow_legacy=False):
    root = entries(tree)
    if set(root) != {SITE, *ROOT_FILES}:
        raise SystemExit("公開ルートの構成が不正です。")
    required(root, b"_config.yml")
    ads = required(root, b"app-ads.txt").split()[2].decode()
    if not re.fullmatch(rb"google\.com,[ \t]*pub-[0-9]{16},[ \t]*DIRECT,[ \t]*[a-fA-F0-9]{16}(?:\r?\n)?",
                        git("cat-file", "blob", ads)):
        raise SystemExit("app-ads.txt の形式が不正です。")
    site = directory(root, SITE)
    with TemporaryDirectory() as folder:
        for line in git("ls-tree", "-r", "-z", site).split(b"\0"):
            if not line:
                continue
            meta, name = line.split(b"\t", 1)
            mode, kind, oid = meta.split()
            path = Path(name.decode())
            if (mode != b"100644" or kind != b"blob" or path.is_absolute()
                    or ".." in path.parts or path.as_posix() != name.decode()
                    or (path.name != ".nojekyll" and path.as_posix() != "keytone/sitemap.xml"
                        and path.suffix not in {".html", ".css", ".js", ".svg", ".png"})):
                raise SystemExit(f"公開対象外のファイルです {path}")
            dest = Path(folder) / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write(git("cat-file", "blob", oid.decode()))
        command = [sys.executable, ROOT / "tests/check_site.py", folder]
        if allow_legacy:
            command.append("--allow-legacy-keytone")
        subprocess.run(command, check=True)


def main():
    parser = ArgumentParser(
        description="コミット済みの公開候補を検査します。公開済みの場合は事前に git fetch origin gh-pages を実行してください。",
        epilog="初回・共通部分を含める場合は all。表示されるコマンドの実行時のみ公開用のコミットとプッシュを行います。")
    parser.add_argument("target", choices=("keytone", "tekuteku", "all"))
    target = parser.parse_args().target
    paths = ["apps", *(name.decode() for name in ROOT_FILES)] if target == "all" else [f"apps/{target}"]
    if git("status", "--porcelain", "--", *paths):
        sys.exit("対象に未コミットの変更があります。内容を確認してコミットしてから実行してください。")
    source = git("rev-parse", "--verify", "HEAD^{tree}").decode().strip()
    try:
        ref = git("rev-parse", "--verify", "--quiet", PAGES + "^{commit}").decode().strip()
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        ref = None
    live = git("rev-parse", "--verify", f"{ref}^{{tree}}").decode().strip() if ref else None
    if live and target != "all":
        verify(live, allow_legacy=True)
    tree = compose(source, live, target)
    verify(tree, allow_legacy=target == "tekuteku")
    if target != "all":
        print(f"{target} のみが対象です。設定・広告・一覧・共通スタイル・他のアプリは公開版のままです。")
    if tree == live:
        print("公開版と同じです。")
        return
    if live:
        print(git("diff", "--name-status", live, tree).decode())
    else:
        print(git("ls-tree", "-r", "--name-only", tree).decode())
    parent = f" -p {ref}" if ref else ""
    print("公開候補を確認しました。次のコマンドは未実行です。")
    print(f"release=$(git commit-tree {tree}{parent} -m 'chore: 公開サイトを更新（{target}）') &&")
    print('git push origin "${release:?}:refs/heads/gh-pages"')


if __name__ == "__main__":
    main()
