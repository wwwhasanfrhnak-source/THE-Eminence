"""Local python-for-android recipe for reportlab.

The bundled p4a ``reportlab`` recipe downloads a source archive from
``hg.reportlab.com`` which now returns HTTP 403, breaking Android builds.
reportlab >= 4.0 is pure Python, so this recipe installs the PyPI sdist
instead. Enabled via ``p4a.local_recipes`` in ``buildozer.spec``.
"""

from pythonforandroid.recipe import PythonRecipe


class ReportLabRecipe(PythonRecipe):
    version = "4.4.10"
    url = (
        "https://files.pythonhosted.org/packages/48/57/"
        "28bfbf0a775b618b6e4d854ef8dd3f5c8988e5d614d8898703502a35f61c/"
        "reportlab-4.4.10.tar.gz"
    )
    sha256sum = (
        "5cbbb34ac3546039d0086deb2938cdec06b12da3cdb836e813258eb33cd28487"
    )
    site_packages_name = "reportlab"
    depends = ["setuptools"]
    call_hostpython_via_targetpython = False


recipe = ReportLabRecipe()
