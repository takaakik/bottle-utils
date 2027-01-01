"""Exercise the installed form catalog through Bottle's request translator."""

import gettext
from importlib.resources import files

import bottle
import pytest
import webtest

from bottle_utils import form
from bottle_utils.i18n import I18NPlugin, I18NWarning, lazy_gettext


LOCALE_DIR = str(files('bottle_utils').joinpath('locale'))


@pytest.fixture(autouse=True)
def isolated_request(bottle_context, monkeypatch):
    monkeypatch.setattr(bottle.BaseTemplate, 'defaults', {})


@pytest.fixture
def japanese():
    bottle.request.gettext = gettext.translation('bottle_utils', LOCALE_DIR, ['ja'])


@pytest.mark.usefixtures('japanese')
@pytest.mark.parametrize('field, value, expected', [
    (form.IntegerField(), 'x', 'この項目の入力内容が正しくありません。'),
    (form.StringField(validators=[form.Required()]), '', 'この項目は必須です。'),
    (form.MultiValueField(validators=[form.Required()]), [], 'この項目は必須です。'),
    (form.StringField(validators=[form.Required(messages={'required': '{value}'})]),
     '', '（空欄）'),
    (form.DateField(), '未定', '「未定」は有効な日付ではありません。'),
    (form.IntegerField(validators=[form.InRangeValidator(2, 4)]),
     '1', '「1」は小さすぎます。'),
    (form.IntegerField(validators=[form.InRangeValidator(2, 4)]),
     '5', '「5」は大きすぎます。'),
    (form.FloatField(validators=[form.InRangeValidator(0)]),
     'nan', '「nan」は有効な数値ではありません。'),
    (form.StringField(validators=[form.LengthValidator(2, 4)]),
     'あ', '2文字以上で入力してください。'),
    (form.StringField(validators=[form.LengthValidator(2, 4)]),
     'あいうえお', '4文字以内で入力してください。'),
    (form.PasswordField(validators=[form.RegexValidator('[0-9]+')]),
     'secret', '入力形式が正しくありません。'),
])
def test_japanese_field_error(field, value, expected):
    class Input(form.Form):
        item = field

    data = Input({'item': value})
    assert not data.is_valid()
    assert str(data.item.error) == expected


@pytest.mark.usefixtures('japanese')
@pytest.mark.parametrize('field, expected', [
    (form.IntegerField(), '整数を入力してください。'),
    (form.FloatField(), '数値を入力してください。'),
    (form.SelectField(), '選択肢の中から選んでください。'),
])
def test_japanese_parse_exception(field, expected):
    class Input(form.Form):
        item = field

    with pytest.raises(ValueError) as exc:
        Input().item.parse('x')
    assert str(exc.value) == expected


@pytest.mark.usefixtures('japanese')
def test_japanese_form_error():
    class Input(form.Form):
        def validate(self):
            raise form.ValidationError('unknown')

    data = Input()
    assert not data.is_valid()
    assert str(data.error) == 'フォームの入力内容に誤りがあります。'


class CodeForm(form.Form):
    code = form.StringField(validators=[form.RegexValidator('[0-9]+')])


def test_catalog_is_opt_in():
    data = CodeForm({'code': 'abc'})
    assert not data.is_valid()
    assert str(data.code.error) == 'Invalid format'
    bottle.request.gettext = gettext.translation('bottle_utils', LOCALE_DIR, ['ja'])
    assert str(data.code.error) == '入力形式が正しくありません。'


@pytest.mark.parametrize('missing_ja', [False, True])
def test_request_languages_and_missing_catalog(monkeypatch, tmp_path, missing_ja):
    app = bottle.Bottle()
    # Isolate the plugin's module-level fallback from process-wide gettext settings.
    monkeypatch.setattr(gettext, 'gettext', gettext.NullTranslations().gettext)
    directory = str(tmp_path) if missing_ja else LOCALE_DIR
    with pytest.warns(I18NWarning) as warnings:
        plugin = I18NPlugin(app, [('ja', '日本語'), ('en', 'English')], 'ja',
                            directory, domain='bottle_utils')
    missing = ['ja', 'en'] if missing_ja else ['en']
    assert [str(w.message) for w in warnings] == [
        f"No MO file found for '{locale}' locale" for locale in missing
    ]

    @app.post('/')
    def submit():
        data = CodeForm(bottle.request.forms)
        assert not data.is_valid()
        return str(data.code.error)

    client = webtest.TestApp(plugin)
    ja = 'Invalid format' if missing_ja else '入力形式が正しくありません。'
    for lang, expected in [('ja', ja), ('en', 'Invalid format'), ('ja', ja)]:
        assert client.post('/' + lang + '/', {'code': 'abc'}).text == expected


def test_application_catalog_takes_priority():
    class ApplicationCatalog(gettext.NullTranslations):
        def gettext(self, message):
            if message == 'Invalid format':
                return '数字のみ入力してください。'
            if message == 'Enter a name':
                return '名前を入力してください。'
            return super().gettext(message)

    class Input(CodeForm):
        name = form.StringField(validators=[
            form.Required(messages={'required': lazy_gettext('Enter a name')})])
        city = form.StringField(validators=[form.Required()])

    catalog = ApplicationCatalog()
    catalog.add_fallback(gettext.translation('bottle_utils', LOCALE_DIR, ['ja']))
    bottle.request.gettext = catalog
    data = Input({'code': 'x'})
    assert not data.is_valid()
    assert str(data.code.error) == '数字のみ入力してください。'
    assert str(data.name.error) == '名前を入力してください。'
    assert str(data.city.error) == 'この項目は必須です。'


@pytest.mark.parametrize('field', [form.IntegerField, form.FloatField])
def test_number_error_rebinding(field, japanese):
    class Order(form.Form):
        amount = field(validators=[form.Required()])
        custom = field(validators=[form.Required()],
                       messages={'required': 'Missing: {value}', 'generic': 'Bad: {value}'})

    order = Order({})
    for raw, standard, custom in [
        ('', 'この項目は必須です。', 'Missing: （空欄）'),
        ('abc', 'この項目の入力内容が正しくありません。', 'Bad: abc'),
        ('2', '', ''),
    ]:
        order.amount.bind_value(raw)
        order.custom.bind_value(raw)
        assert order.is_valid() is (not standard)
        assert str(order.amount.error) == standard
        assert str(order.custom.error) == custom
