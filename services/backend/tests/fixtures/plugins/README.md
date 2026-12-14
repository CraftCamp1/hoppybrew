Made-up plugins for `tests/test_modules/test_plugins.py`: one that registers
one of everything, and the ways a plugin can fail (raises while registering,
cannot be imported, has no `register`). `hb_test_not_a_plugin` has no
`plugin.py`, so the loader passes it by.
