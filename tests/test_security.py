from outagebell.security import LOGIN_WINDOW_SECONDS, MAXIMUM_LOGIN_ATTEMPTS, LoginLimiter


def use_all_attempts(limiter, address):
    return [limiter.register_attempt(address, 0) for _ in range(MAXIMUM_LOGIN_ATTEMPTS)]


def test_attempts_are_limited_per_address():
    limiter = LoginLimiter()

    assert all(use_all_attempts(limiter, "192.0.2.1"))
    assert not limiter.register_attempt("192.0.2.1", 1)
    assert limiter.register_attempt("192.0.2.2", 1)


def test_attempts_are_allowed_again_after_the_window():
    limiter = LoginLimiter()
    use_all_attempts(limiter, "192.0.2.1")

    assert limiter.register_attempt("192.0.2.1", LOGIN_WINDOW_SECONDS)


def test_successful_login_resets_the_counter():
    limiter = LoginLimiter()
    use_all_attempts(limiter, "192.0.2.1")
    limiter.reset("192.0.2.1")

    assert limiter.register_attempt("192.0.2.1", 1)
