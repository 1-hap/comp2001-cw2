from marshmallow import Schema, fields, validate


class ProfileCreateSchema(Schema):
    """Body for POST /profiles - a new profile needs only a username."""

    username = fields.String(required=True, validate=validate.Length(min=3, max=50))


class ProfileUpdateSchema(Schema):
    """Body for PUT /profiles/{user_id} - every field is optional."""

    username = fields.String(validate=validate.Length(min=3, max=50))
    bio = fields.String(validate=validate.Length(max=500))
    photo_url = fields.Url(schemes={"https"}, validate=validate.Length(max=500))
    date_of_birth = fields.Date()
    city = fields.String(validate=validate.Length(min=1, max=100))
    country = fields.String(validate=validate.Length(min=1, max=100))
    units = fields.String(validate=validate.OneOf(["Metric", "Imperial"]))
    role = fields.String(validate=validate.OneOf(["Member", "Admin"]))


class ActivitySchema(Schema):
    """One activity with the user's skill level."""

    name = fields.String(required=True, validate=validate.Length(min=1, max=50))
    skill_level = fields.String(
        load_default="Beginner",
        validate=validate.OneOf(["Beginner", "Intermediate", "Advanced"]),
    )


class ActivitiesSchema(Schema):
    """Body for PUT /profiles/{user_id}/activities."""

    activities = fields.List(
        fields.Nested(ActivitySchema), required=True, validate=validate.Length(max=10)
    )


profile_create_schema = ProfileCreateSchema()
profile_update_schema = ProfileUpdateSchema()
activities_schema = ActivitiesSchema()
