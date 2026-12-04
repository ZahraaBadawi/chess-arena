"""WTForms (Flask-WTF adds CSRF protection to every form automatically)."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import BooleanField, PasswordField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional


class LoginForm(FlaskForm):
    login = StringField("login", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("password", validators=[DataRequired(), Length(max=128)])
    remember = BooleanField("remember")


class RegisterForm(FlaskForm):
    username = StringField("username", validators=[DataRequired(), Length(min=3, max=24)])
    email = StringField("email", validators=[DataRequired(), Email(check_deliverability=False), Length(max=120)])
    password = PasswordField("password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField("confirm", validators=[DataRequired(), EqualTo("password")])


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("current", validators=[DataRequired()])
    new_password = PasswordField("new", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField("confirm", validators=[DataRequired(), EqualTo("new_password")])


class ProfileForm(FlaskForm):
    display_name = StringField("display_name", validators=[Optional(), Length(max=40)])
    bio = TextAreaField("bio", validators=[Optional(), Length(max=300)])
    country = StringField("country", validators=[Optional(), Length(max=60)])
    avatar = FileField("avatar")
