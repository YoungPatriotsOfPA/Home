const nonnegative = (value) => Math.max(0, Number(value) || 0);

/** Illustrative §25F donor calculation; actual Form 8525 may differ. */
export function estimateDonorCredit({donation, stateCredit, availableFederalTax, joint}) {
  const limit = joint ? 3400 : 1700;
  const qualifiedAfterStateCredit = Math.max(0, nonnegative(donation) - nonnegative(stateCredit));
  const potentialCredit = Math.min(limit, qualifiedAfterStateCredit);
  const usableThisYear = Math.min(potentialCredit, nonnegative(availableFederalTax));
  return {
    limit,
    potentialCredit,
    usableThisYear,
    unusedPotential: potentialCredit - usableThisYear,
  };
}

/** Annual household out-of-pocket comparison; school property tax is common to all options. */
export function compareSchoolCosts({children, tuitionPerChild, privateOther, scholarship, publicOther, homeMaterials, homeClasses, evaluator, earningsChange, schoolPropertyTax, pa529Withdrawal, extraHoursWeekly}) {
  const count = Math.max(1, Math.min(20, Math.floor(nonnegative(children) || 1)));
  const tax = nonnegative(schoolPropertyTax);
  const privateGross = count * nonnegative(tuitionPerChild) + nonnegative(privateOther);
  const confirmedScholarship = Math.min(privateGross, nonnegative(scholarship));
  const privateNet = privateGross - confirmedScholarship;
  const publicNet = nonnegative(publicOther);
  const homeNet = nonnegative(homeMaterials) + nonnegative(homeClasses) + nonnegative(evaluator) + nonnegative(earningsChange);
  // Conservatively count tuition after scholarship; other costs may or may not qualify.
  const tuitionAfterScholarship = Math.max(0, count * nonnegative(tuitionPerChild) - confirmedScholarship);
  const planned529 = Math.min(tuitionAfterScholarship, count * 20000, nonnegative(pa529Withdrawal));
  return {
    children: count,
    scholarshipApplied: confirmedScholarship,
    privateGross,
    publicTotal: publicNet + tax,
    privateTotal: privateNet + tax,
    homeTotal: homeNet + tax,
    propertyTaxEach: tax,
    privateCashAfter529: privateNet - planned529 + tax,
    pa529Used: planned529,
    extraTimeAnnual: nonnegative(extraHoursWeekly) * 36,
  };
}

/** Income screen from PA DCED's published EITC/OSTC threshold, checked Nov. 28, 2026. */
export function scholarshipIncomeScreen({householdIncome, dependents}) {
  const limit = 122322 + Math.max(0, Math.floor(nonnegative(dependents))) * 21531;
  if (householdIncome === '' || householdIncome === null || householdIncome === undefined) return {limit, withinPublishedLimit: null};
  const income = Number(householdIncome);
  return {limit, withinPublishedLimit: Number.isFinite(income) && income >= 0 ? income <= limit : null};
}
