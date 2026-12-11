from secrets import token_urlsafe

import pytest
from pydantic import TypeAdapter, ValidationError

from piap.init_admin import hidden_input
from piap.security_schemas import Credentials, NewUser, Password, PasswordChange


@pytest.mark.parametrize("username", ["admin", "administrator"])
def test_password_input_preserves_spaces_across_cli_and_api(username):
    password = f" {token_urlsafe(9)} "
    cli_password = TypeAdapter(Password).validate_python(password)
    login = Credentials(username=f" {username} ", password=password)
    new_user = NewUser(username=username, password=password, roles=["administrator"])
    change = PasswordChange(current_password=password, new_password=password)

    assert login.username == username
    for secret in (cli_password, login.password, new_user.password, change.current_password, change.new_password):
        assert secret.get_secret_value() == password


def test_new_password_minimum_applies_to_cli_and_api():
    password = token_urlsafe(8)
    assert len(password) == 11
    with pytest.raises(ValidationError):
        TypeAdapter(Password).validate_python(password)
    with pytest.raises(ValidationError):
        NewUser(username="admin", password=password, roles=["administrator"])
    with pytest.raises(ValidationError, match="excluding leading and trailing whitespace"):
        TypeAdapter(Password).validate_python(f" {password} ")
    with pytest.raises(ValidationError, match="excluding leading and trailing whitespace"):
        NewUser(username="admin", password=f" {password} ", roles=["administrator"])


def test_hidden_prompt_recombines_windows_surrogate_pairs(monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda _: "\ud83d\ude00")
    assert hidden_input("Password: ") == "\U0001f600"
