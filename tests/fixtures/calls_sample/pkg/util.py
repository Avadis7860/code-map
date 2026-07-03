"""Fixture : module utilitaire (cibles de résolution `import` + collision de nom `shared`)."""


def helper():
    return 1


def shared():  # même nom que other.shared → collision tranchée par le qualifieur de module
    return "util"
