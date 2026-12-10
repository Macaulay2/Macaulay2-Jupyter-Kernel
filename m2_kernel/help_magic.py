import re
from metakernel.magics.help_magic import HelpMagic

class M2HelpMagic(HelpMagic):
    "The help magic, without the ? prefix, since ?x and ??x are M2 code."

    def _prep_text(self, text):
        # metakernel's expects a help prefix
        return re.sub(r"\A%%?help\b", "", text.strip()).strip()
