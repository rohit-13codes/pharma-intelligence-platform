from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, SecretStr, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from piap.operations_schemas import Input

Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=64,
                                           pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]
NEW_PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def validate_password_padding(password: SecretStr) -> SecretStr:
    if len(password.get_secret_value().strip()) < NEW_PASSWORD_MIN_LENGTH:
        raise PydanticCustomError(
            "password_padding", f"Password needs at least {NEW_PASSWORD_MIN_LENGTH} characters excluding leading and trailing whitespace."
        )
    return password


Password = Annotated[
    SecretStr, Field(min_length=NEW_PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH),
    AfterValidator(validate_password_padding),
]
ExistingPassword = Annotated[SecretStr, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]
RoleList = Annotated[list[Annotated[str, Field(max_length=32)]], Field(min_length=1, max_length=6)]


class PasswordInput(Input):
    # Whitespace is part of a password. Only the username is stripped.
    model_config = ConfigDict(str_strip_whitespace=False)


class Credentials(PasswordInput):
    username: Username
    password: ExistingPassword


class NewUser(PasswordInput):
    username: Username
    password: Password
    roles: RoleList


class AccountChange(Input):
    active: bool
    roles: RoleList


class PasswordChange(PasswordInput):
    current_password: ExistingPassword
    new_password: Password


class PermissionChange(Input):
    permissions: Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=60)]

Email = Annotated[str, StringConstraints(
    strip_whitespace=True, max_length=254,
    pattern=r"^[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$",
)]
Token = Annotated[SecretStr, Field(min_length=40, max_length=100)]


class EmailRequest(Input):
    email: Email


class ConfirmedPassword(PasswordInput):
    password: Password
    confirm_password: ExistingPassword

    @model_validator(mode="after")
    def match_passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords must match")
        return self


class Registration(ConfirmedPassword):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: Email
    username: Username


class Verification(PasswordInput):
    token: Token
    password: ExistingPassword


class PasswordReset(ConfirmedPassword):
    token: Token


class RegistrationReview(Input):
    decision: Literal["approved", "rejected"]
