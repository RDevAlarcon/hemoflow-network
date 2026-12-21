from datetime import date
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_serializer, model_validator, ValidationError


class Settings(BaseSettings):
    app_env: str = "development"
    app_version: str = "0.1.0"
    database_url: str = Field(repr=False)
    reference_date: date = date(2026, 12, 16)
    timezone: str = "America/Santiago"
    demo_mode: bool = False
    demo_database_allowed_port: int = Field(default=55430,ge=1,le=65535)
    demo_api_port: int = Field(default=8032,ge=1,le=65535)
    demo_csrf_secret: str | None = Field(default=None,repr=False)
    demo_public_url: str | None = None
    demo_validation_schema: str | None = Field(default=None,repr=False,exclude=True)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore",hide_input_in_errors=True)

    @field_serializer('database_url','demo_csrf_secret')
    def private_serialization(self,value):
        return '[REDACTED]' if value is not None else None

    @model_validator(mode='wrap')
    @classmethod
    def safe_validation(cls,values,handler):
        try:
            return handler(values)
        except ValidationError as error:
            safe=[{'type':'value_error','loc':item['loc'],'input':'[REDACTED]',
                   'ctx':{'error':ValueError('Configuración no válida; valor omitido')}}
                  for item in error.errors(include_input=False,include_url=False)]
            raise ValidationError.from_exception_data(cls.__name__,safe,hide_input=True) from None


@lru_cache
def get_settings() -> Settings:
    return Settings()
