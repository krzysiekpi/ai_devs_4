const puppeteer = require('puppeteer');

(async () => {
  try {
    const browser = await puppeteer.launch({ headless: 'new', args: ['--no-sandbox'] });
    const page = await browser.newPage();
    
    console.error('Navigating to OKO...');
    await page.goto('https://oko.ag3nts.org/', { waitUntil: 'domcontentloaded' });
    
    // Get all form inputs
    const formInfo = await page.evaluate(() => {
      const form = document.querySelector('form');
      if (!form) return { error: 'No form found' };
      
      const inputs = form.querySelectorAll('input');
      const inputInfo = [];
      inputs.forEach(i => {
        inputInfo.push({
          type: i.type,
          name: i.name,
          placeholder: i.placeholder,
          value: i.value
        });
      });
      
      const buttons = form.querySelectorAll('button');
      const buttonInfo = [];
      buttons.forEach(b => {
        buttonInfo.push({ text: b.textContent, type: b.type });
      });
      
      return { inputs: inputInfo, buttons: buttonInfo, form: !!form };
    });
    
    console.error('Form info: ' + JSON.stringify(formInfo));
    
    // Fill the form
    const inputs = await page.$$('input');
    console.error('Filling fields...');
    await inputs[0].type('Zofia');  // login
    await inputs[1].type('Zofia2026!');  // password
    await inputs[2].type('$API_KEY');  // access_key
    
    // Click submit button
    const submitBtn = await page.$('button[type="submit"]');
    if (submitBtn) {
      console.error('Clicking submit button...');
      await submitBtn.click();
      await new Promise(r => setTimeout(r, 5000));
    }
    
    // Check current URL
    const url = page.url();
    console.error('Current URL: ' + url);
    
    // Get page content
    const content = await page.evaluate(() => document.body.innerText.substring(0, 300));
    console.error('Page content: ' + content);
    
    await browser.close();
  } catch (e) {
    console.error('Error: ' + e.message);
    process.exit(1);
  }
})();
