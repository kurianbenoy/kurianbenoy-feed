import pytest

from kfeed.net import BlockedURL, check_url


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/", "http://localhost:8080/",
                                 "http://169.254.169.254/latest/meta-data", "http://10.0.0.5/", "http://[::1]/"])
def test_private_and_odd_urls_are_blocked(url):
    with pytest.raises(BlockedURL):
        check_url(url)
