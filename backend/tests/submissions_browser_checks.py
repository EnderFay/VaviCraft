"""Verify the contact block with a trusted click in the preview."""
import time
from pathlib import Path
from tempfile import TemporaryDirectory


def check_submissions(driver, result):
    sessions = {}

    def wait(test, label):
        for _ in range(60):
            output = test()
            if output:
                return output
            time.sleep(.1)
        raise AssertionError(label)

    def frame(expression):
        for target in driver.call('Target.getTargets')['targetInfos']:
            if target['type'] != 'iframe' or target['url'] != 'about:srcdoc':
                continue
            try:
                session = sessions.get(target['targetId'])
                if not session:
                    session = driver.call('Target.attachToTarget', {'targetId':target['targetId'],'flatten':True})['sessionId']
                    sessions[target['targetId']] = session
                evaluation = driver.call('Runtime.evaluate', {'expression':expression,'returnByValue':True}, session_id=session)
                if evaluation.get('result', {}).get('value'):
                    return evaluation['result']['value']
            except RuntimeError:
                continue
        for entry in driver.call('Page.getFrameTree')['frameTree'].get('childFrames', []):
            try:
                context = driver.call('Page.createIsolatedWorld', {'frameId':entry['frame']['id']})['executionContextId']
                evaluation = driver.call('Runtime.evaluate', {'expression':expression,'contextId':context,'returnByValue':True})
                if evaluation.get('result', {}).get('value'):
                    return evaluation['result']['value']
            except RuntimeError:
                continue

    def click_submit():
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'})")
        point = wait(lambda:frame("""(()=>{
          const button=document.querySelector('[data-vavicraft-form-submit]');
          if(!button)return false;
          button.scrollIntoView({block:'center'});
          const rect=button.getBoundingClientRect();
          return [rect.left+rect.width/2,rect.top+rect.height/2,innerWidth,innerHeight];
        })()"""), 'form submit button is visible')
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        outer = driver.evaluate("$('site-frame').getBoundingClientRect().toJSON()")
        x = outer['left'] + point[0]*outer['width']/point[2]
        y = outer['top'] + point[1]*outer['height']/point[3]
        for event in ('mousePressed','mouseReleased'):
            driver.call('Input.dispatchMouseEvent', {'type':event,'x':x,'y':y,'button':'left','clickCount':1})

    try:
        driver.evaluate("$('element-tree').click()")
        wait(lambda:driver.evaluate("visualEditor.mode==='edit' && siteTools.ready && siteTools.outline.some(node=>node.tag==='body')"),
             'editor opens the element tree')
        driver.evaluate("""$('outline-list').querySelector('[data-node="'+siteTools.outline.find(node=>node.tag==='body').id+'"]').click()""")
        wait(lambda:driver.evaluate("visualEditor.selection?.tag==='body'"), 'body can be selected')
        driver.evaluate("$('block-library-open').click()")
        wait(lambda:driver.evaluate("$('block-library-list').textContent.includes('Вставить форму')"), 'library shows contact form')
        driver.evaluate("$('block-library-list').querySelector('button').click()")
        wait(lambda:driver.evaluate("!busy && !$('block-library-dialog').open"), 'form is saved')
        driver.evaluate("$('mode-test').click()")
        wait(lambda:frame("document.querySelector('[data-vavicraft-form-fields]')?.disabled===false"), 'preview enables the test form')
        wait(lambda:frame("""(()=>{
          const form=document.querySelector('[data-vavicraft-form]');
          if(!form)return false;
          form.addEventListener('invalid',()=>{form.dataset.qaInvalid='1'},{capture:true,once:true});
          return true;
        })()"""), 'form validation can be observed')
        click_submit()
        wait(lambda:frame("document.querySelector('[data-vavicraft-form]')?.dataset.qaInvalid==='1'"), 'empty input is rejected')
        wait(lambda:frame("""(()=>{
          const form=document.querySelector('[data-vavicraft-form]');
          if(!form)return false;
          form.elements.name.value='Тест формы';
          form.elements.email.value='test@example.invalid';
          form.elements.message.value='Тестовое сообщение';
          return form.checkValidity();
        })()"""), 'form accepts valid inputs')
        click_submit()
        wait(lambda:frame("document.querySelector('[data-vavicraft-form-status]')?.textContent.includes('заявка сохранена')"),
             'browser submission is saved')
        driver.evaluate("$('submissions-open').click()")
        wait(lambda:driver.evaluate("""$('submissions-dialog').open && $('submissions-list').children.length===1 &&
          $('submissions-list').textContent.includes('Тестовое сообщение') && !$('submissions-download').disabled"""),
             'submitted test request appears in the list and enables CSV')
        directory = Path(__file__).resolve().parents[1] / 'data' / 'redesign-qa'
        with TemporaryDirectory(dir=directory) as download_dir:
            driver.call('Browser.setDownloadBehavior', {'behavior':'allow','downloadPath':download_dir})
            try:
                driver.evaluate("$('submissions-download').click()")
                csv = Path(download_dir) / 'submissions.csv'
                wait(lambda:csv.is_file() and 'Тестовое сообщение' in csv.read_text(encoding='utf-8-sig'),
                     'browser downloads the submitted request as CSV')
            finally:
                driver.call('Browser.setDownloadBehavior', {'behavior':'default'})
        result['checks']['form from library submits once, displays the request and downloads CSV'] = True
    except Exception as error:
        result['errors'].append(str(error))
