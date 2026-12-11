"""Shared output contract for supported AI providers."""

PROJECT_SCHEMA = {
    'type': 'object',
    'required': ['project_name', 'files'],
    'additionalProperties': False,
    'properties': {
        'project_name': {'type': 'string', 'minLength': 1, 'maxLength': 200},
        'files': {
            'type': 'object',
            'required': ['index.html'],
            'properties': {'index.html': {'type': 'string', 'minLength': 1}},
            'additionalProperties': {'type': 'string'},
        },
    },
}
