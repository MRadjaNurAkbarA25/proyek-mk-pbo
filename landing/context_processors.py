"""Context processor identitas bengkel untuk template."""
from bengkel_project.identitas import info_bengkel as _info_bengkel


def info_bengkel(request):
    return _info_bengkel()
