# Use a private index

Some options look up packages: `--package`, `--dependencies`, `--max-total-size` and `slim --verify`. They ask pip, so if pip already finds your private packages, slimify does too and you can skip this page.

[`slimify history`](history.md) uses the same address, but asks the index itself. So it only finds a password in the address, and not in a `.netrc` file or a keyring.

## Set the address

Add `index-url` to your settings, so that it works the same for everyone who has the repository:

```toml title=".slimify.toml"
--8<-- "tests/usage/private/slimify.toml"
```

It is the address that you would give to `pip install --index-url`. It wins over what pip is set up for, and the other settings of pip still count, such as those for certificates and a proxy.

## Keep the password out of the file

A settings file is usually committed, and everyone who can read the repository can read it. So slimify refuses an address with a password there. Some indexes take a token in place of the user name. Slimify can't recognize those, so keep them out of the file yourself.

There are better places for a password:

| Place | When |
| --- | --- |
| [A `.netrc` file or a keyring](https://pip.pypa.io/en/stable/topics/authentication/) | On your own computer. pip finds the password there, and the address stays as it is |
| The variable `SLIMIFY_INDEX_URL` | In CI. It replaces the address in the file with one that has the password |

```console
--8<-- "tests/usage/private_index.console"
```

If the name or password has characters such as `@` or `/`, write them as `%40` and `%2F`.

Avoid `--index-url` for an address with a password. Your shell remembers what you typed, and others on the same computer can see the options of a running program. Slimify itself hands the address to pip in a way that they can't see.

## In GitHub Actions

Store the password as a [secret](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets), and set the variable for the job. [The action](action.md) uses it too.

```yaml
jobs:
  check:
    runs-on: ubuntu-latest
    env:
      SLIMIFY_INDEX_URL: https://ci:${{ secrets.INDEX_PASSWORD }}@packages.example.org/simple
```

## More than one index

The best solution is one address that has everything. Most private indexes can pass on requests for public packages to PyPI.

If yours can't, set `PIP_EXTRA_INDEX_URL` or [`extra-index-url`](https://pip.pypa.io/en/stable/cli/pip_install/#cmdoption-extra-index-url) for pip. Be careful: pip takes the highest version from any index. Someone who publishes a package on PyPI under the name of your private one can get theirs chosen. That is why slimify has no setting for it.

## Good to know

- **Files may be downloaded.** Slimify asks the index how large each file is, without a password. If the index refuses, pip downloads those files to a temporary directory to measure them.
- **`--build` is separate.** The build tool gets what it needs from the index that it is set up for itself.
- **Without pip, slimify runs it through uv.** uv then gets pip from its own index, which you can set with [`UV_DEFAULT_INDEX`](https://docs.astral.sh/uv/reference/environment/#uv_default_index).
