from audit.rules import known_vulns as kv


def test_version_ranges():
    assert kv.advisories("npm", "jquery", "3.4.1")
    assert not kv.advisories("npm", "jquery", "3.5.0")
    assert kv.advisories("npm", "bootstrap", "4.2.0")       # second range: 4.0.0 to 4.3.1
    assert not kv.advisories("npm", "bootstrap", "4.3.1")
    assert not kv.advisories("npm", "unknown-lib", "0.0.1")


def test_declared_ranges():
    assert kv._range_min("^4.17.4") == ("4.17.4", "caret")
    assert kv._range_min("4.17.15") == ("4.17.15", "exact")
    assert kv._range_min("git+https://x") is None
    assert kv._can_reach("caret", "4.17.4", "4.17.21")        # ^4.17.4 may install the fix
    assert not kv._can_reach("caret", "3.3.7", "4.0.0")
    assert not kv._can_reach("exact", "4.17.15", "4.17.21")


def test_cdn_urls():
    pat = kv._lib_pattern()
    for url, name, ver in [
        ("https://cdnjs.cloudflare.com/ajax/libs/jquery/3.4.1/jquery.js", "jquery", "3.4.1"),
        ("https://cdnjs.cloudflare.com/ajax/libs/twitter-bootstrap/3.3.7/js/bootstrap.js", "twitter-bootstrap", "3.3.7"),
        ("https://cdn.jsdelivr.net/npm/lodash@4.17.15/lodash.min.js", "lodash", "4.17.15"),
        ("js/jquery-1.12.4.min.js", "jquery", "1.12.4"),
    ]:
        m = pat.search(url)
        assert m and (m.group(1).lower(), m.group(2)) == (name, ver), url
