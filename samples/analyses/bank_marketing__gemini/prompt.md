I'm the marketing director at a mid-sized retail bank. I've uploaded the call log from our term-deposit telemarketing campaigns: `data/bank_marketing.csv` (semicolon-separated, 41,188 calls, May 2008 to November 2010). Each row is one phone contact with a client and whether they ended up subscribing to a term deposit (`y`).

Column guide from our data team:
- age, job, marital, education, default (has credit in default?), housing (has a housing loan?), loan (has a personal loan?)
- contact (contact type: cellular or telephone), month and day_of_week of the last contact, duration (last contact duration, in seconds)
- campaign (number of contacts performed during this campaign for this client, including this one), pdays (days since the client was last contacted in a previous campaign; 999 means never previously contacted), previous (number of contacts before this campaign), poutcome (outcome of the previous campaign)
- emp.var.rate, cons.price.idx, cons.conf.idx, euribor3m, nr.employed (economic indicators at the time of the call)
- y: did the client subscribe? (yes/no)

What I need from you:
1. What actually drives a client to subscribe? Which factors matter most?
2. Which client segments should we prioritize (and which should we stop calling) in next quarter's campaign?
3. Does how and when we call matter: contact channel, month, day of week, number of attempts, call length?
4. Roughly how much could we lift the subscription rate if we follow your recommendations?

Please give me a written report I can share with our head of retail, with the key numbers and 3-5 specific recommendations.
