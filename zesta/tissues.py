"""Sample text for the nine HEST-Bench tasks, as given to the agent in the paper's runs.

Each entry has the one-line description of the section (`organ`), a short form used in retrieval prompts (`short`),
the platform (`xenium` = imaging-based, counts summed in 100-um pseudo-spots; `visium` = sequencing-based spots) and the
examples of tissue categories named in the task text (`examples`). The wording is part of the prompt and is kept verbatim.
"""

TISSUES = {
    'COAD': dict(
        organ='Human colon: a colorectal cancer resection section, H&E stained.',
        short='human colon, colorectal cancer resection',
        platform='xenium',
        examples='normal colonic mucosa with goblet cells, tumour epithelium, smooth muscle, lymphoid aggregate, inflamed stroma, mucin pool, fat or empty space',
    ),
    'CCRCC': dict(
        organ='Human kidney: a clear cell renal cell carcinoma resection section, H&E stained.',
        short='human kidney, clear cell renal cell carcinoma resection',
        platform='visium',
        examples='clear-cell tumour, tumour with eosinophilic or higher-grade cells, normal tubules, glomeruli, fibrous stroma or capsule, vessels and haemorrhage, necrosis, immune infiltrate, fat or empty space',
    ),
    'LUNG': dict(
        organ='Human lung: a lung cancer resection section, H&E stained.',
        short='human lung, lung cancer resection',
        platform='xenium',
        examples='tumour epithelium, normal alveolar parenchyma, bronchial or bronchiolar epithelium, fibrotic stroma, lymphoid aggregate or immune infiltrate, macrophage-filled airspaces, vessels and blood, necrosis, fat or empty space',
    ),
    'SKCM': dict(
        organ='Human skin: a melanoma section, H&E stained.',
        short='human skin, melanoma',
        platform='xenium',
        examples='melanoma tumour cells, heavily pigmented areas, epidermis, dermal stroma, immune infiltrate, vessels, adnexal structures, necrosis, fat or empty space',
    ),
    'PAAD': dict(
        organ='Human pancreas: a pancreatic ductal adenocarcinoma resection section, H&E stained.',
        short='human pancreas, pancreatic ductal adenocarcinoma resection',
        platform='xenium',
        examples='tumour glands, desmoplastic stroma, normal acinar tissue, islets, normal ducts, immune infiltrate, nerves, vessels, fat or empty space',
    ),
    'IDC': dict(
        organ='Human breast: an invasive ductal carcinoma section, H&E stained.',
        short='human breast, invasive ductal carcinoma',
        platform='xenium',
        examples='invasive tumour, ductal carcinoma in situ, normal ducts and lobules, fibrous stroma, immune infiltrate, vessels, necrosis, fat or empty space',
    ),
    'PRAD': dict(
        organ='Human prostate: a prostate cancer section, H&E stained.',
        short='human prostate, prostate cancer',
        platform='visium',
        examples='tumour glands, benign glands, fibromuscular stroma, immune infiltrate, nerves, vessels, fat or empty space',
    ),
    'READ': dict(
        organ='Human rectum: a rectal cancer section, H&E stained.',
        short='human rectum, rectal cancer',
        platform='visium',
        examples='normal rectal mucosa with goblet cells, tumour epithelium, smooth muscle, lymphoid aggregate, inflamed stroma, mucin pool, fat or empty space',
    ),
    'LYMPH_IDC': dict(
        organ='Human lymph node: a lymph node with metastatic invasive ductal carcinoma of the breast, H&E stained.',
        short='human lymph node with metastatic breast carcinoma',
        platform='visium',
        examples='metastatic tumour, lymphoid follicles and germinal centres, interfollicular T-cell zone, sinuses, capsule and fibrous tissue, vessels, fat or empty space',
    ),
}


def get(task=None, organ=None, short=None, platform=None, examples=None):
    """Return the sample text of a HEST-Bench task, or build one from the given fields for another tissue."""
    if task is not None and organ is None:
        if task not in TISSUES:
            raise KeyError(f'no built-in text for task {task!r}; give --organ, --platform and --examples')
        return dict(TISSUES[task])
    if not (organ and platform and examples):
        raise ValueError('a custom tissue needs organ, platform and examples')
    if platform not in ('xenium', 'visium'):
        raise ValueError("platform must be 'xenium' or 'visium'")
    return dict(organ=organ, short=short or organ.rstrip('.'), platform=platform, examples=examples)
