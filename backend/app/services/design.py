"""Deterministic design overrides; no model or external requests."""
import re

FONTS = {
    'system': 'system-ui, -apple-system, "Segoe UI", sans-serif',
    'arial': 'Arial, Helvetica, sans-serif',
    'georgia': 'Georgia, "Times New Roman", serif',
    'mono': 'Consolas, "Courier New", monospace',
}
START = '<!-- vavicraft:quick-design:start -->'
END = '<!-- vavicraft:quick-design:end -->'
BLOCK = re.compile(re.escape(START) + r'.*?' + re.escape(END) + r'\r?\n?', re.DOTALL)
PROJECT_STYLES = '_project_styles'
SHADOWS = {'none': 'none', 'soft': '0 4px 16px rgb(0 0 0 / 12%)', 'strong': '0 12px 32px rgb(0 0 0 / 25%)'}


def apply_design(files, options, page='index.html'):
    result = dict(files)
    source = result[page]
    # Only replace our own override; original styles and other files stay intact.
    source = BLOCK.sub('', source)
    rules = []
    if options.get('background'):
        rules.append('html, body, body main, body section, body > header, body > footer, body .hero { background: ' + options['background'] + ' !important; }')
    if options.get('font'):
        rules.append('body, body :where(h1,h2,h3,h4,h5,h6,p,a,li,label,input,textarea,select,button,blockquote,small,strong,span,div) { font-family: ' + FONTS[options['font']] + ' !important; }')
    if options.get('radius') is not None:
        rules.append('body :where(button,input,textarea,select,img,.card,.btn,.button,[role="button"]) { border-radius: ' + str(options['radius']) + 'px !important; }')
    if rules:
        block = START + '\n<style id="vavicraft-quick-design">\n' + '\n'.join(rules) + '\n</style>\n' + END
        # Append at the end of the document so overrides follow original styles.
        match = re.search(r'</body\s*>', source, re.IGNORECASE)
        source = source[:match.start()] + block + '\n' + source[match.start():] if match else source + '\n' + block
    result[page] = source
    return result


def page_options(design,page):
    design=design or {}
    return {key:value for key,value in design.items() if key not in ('_pages',PROJECT_STYLES)} if page=='index.html' else design.get('_pages',{}).get(page,{})


def with_page_options(design,page,options):
    design=dict(design or {})
    if page=='index.html':
        return {**options,**{key:design[key] for key in ('_pages',PROJECT_STYLES) if key in design}}
    design['_pages']={**design.get('_pages',{}),page:options}
    return design
