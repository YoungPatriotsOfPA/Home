import test from 'node:test';
import assert from 'node:assert/strict';
import {estimateDonorCredit, compareSchoolCosts, scholarshipIncomeScreen} from './calculator.mjs';

test('donor credit respects cap, state credit and available federal tax', () => {
  assert.deepEqual(estimateDonorCredit({donation: 4000, stateCredit: 500, availableFederalTax: 900, joint: false}), {
    limit: 1700, potentialCredit: 1700, usableThisYear: 900, unusedPotential: 800,
  });
  assert.equal(estimateDonorCredit({donation: 3400, stateCredit: 0, availableFederalTax: 5000, joint: true}).usableThisYear, 3400);
  assert.equal(estimateDonorCredit({donation: 600, stateCredit: 700, availableFederalTax: 5000, joint: false}).usableThisYear, 0);
});

test('family comparison never treats property tax or a 529 withdrawal as savings', () => {
  const result = compareSchoolCosts({children: 2, tuitionPerChild: 10000, privateOther: 1000, scholarship: 5000, publicOther: 600, homeMaterials: 1200, homeClasses: 800, evaluator: 200, earningsChange: 3000, schoolPropertyTax: 3500, pa529Withdrawal: 4000, extraHoursWeekly: 4});
  assert.equal(result.publicTotal, 4100);
  assert.equal(result.privateTotal, 19500);
  assert.equal(result.homeTotal, 8700);
  assert.equal(result.privateCashAfter529, 15500);
  assert.equal(result.privateTotal - result.privateCashAfter529, 4000);
  assert.equal(result.extraTimeAnnual, 144);
});

test('income screen is only a threshold comparison', () => {
  assert.equal(scholarshipIncomeScreen({householdIncome: 143853, dependents: 1}).withinPublishedLimit, true);
  assert.equal(scholarshipIncomeScreen({householdIncome: 143854, dependents: 1}).withinPublishedLimit, false);
});
