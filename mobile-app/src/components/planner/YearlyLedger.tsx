import React, { useState } from 'react';
import { YearProjection } from '../../engine/financeEngine';
import { Table, Search, Download, HelpCircle } from 'lucide-react';

interface Props {
  projections: YearProjection[];
}

export const YearlyLedger: React.FC<Props> = ({ projections }) => {
  const [searchAge, setSearchAge] = useState<string>('');
  const [showHelper, setShowHelper] = useState<boolean>(false);

  const filtered = projections.filter((p) => {
    if (!searchAge) return true;
    return p.age.toString().includes(searchAge) || (p.marketYear && p.marketYear.toString().includes(searchAge));
  });

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(val);

  const hasOtherAssets = projections.some((p) => p.edu > 0 || p.property > 0);
  const hasMarketYear = projections.some((p) => p.marketYear !== undefined);
  const hasLifeInsurance = projections.some((p) => p.lifeInsurancePremium > 0);
  const hasGifts = projections.some((p) => p.giftAmount > 0);

  const exportCSV = () => {
    const headers = [
      'Age',
      'Status',
      ...(hasMarketYear
        ? [
            'Market Year',
            'Applied S&P (Growth/401k/Roth)',
            'Applied FBALX (Balanced)',
            'Applied Cash Yield',
          ]
        : []),
      'Earned Income',
      'Social Security',
      'Total Income',
      'Income Tax',
      'Living Expense',
      'Life Insurance',
      'Gifts',
      'Total Expense',
      '401(k) Contrib',
      'Roth Contrib',
      'Deficit/Surplus',
      'Cash Savings',
      'Growth Inv',
      'Balanced Inv',
      '401(k)',
      'Roth IRA',
      'Other Assets (Property/Edu)',
      'Total Net Assets',
    ];

    const rows = projections.map((p) => [
      p.age,
      p.isRetired ? 'Retired' : 'Working',
      ...(hasMarketYear
        ? [
            p.marketYear || '',
            `${(p.appliedGrowthRate * 100).toFixed(1)}%`,
            `${(p.appliedBalanceRate * 100).toFixed(1)}%`,
            `${(p.appliedCashRate * 100).toFixed(1)}%`,
          ]
        : []),
      p.earnedIncome.toFixed(0),
      (p.ssA + p.ssB).toFixed(0),
      p.totalIncome.toFixed(0),
      p.incomeTax.toFixed(0),
      p.otherExpenses.toFixed(0),
      p.lifeInsurancePremium.toFixed(0),
      (p.giftAmount || 0).toFixed(0),
      p.totalExpense.toFixed(0),
      p.contrib401k.toFixed(0),
      p.rothContrib.toFixed(0),
      p.deficit.toFixed(0),
      p.cash.toFixed(0),
      p.growthInv.toFixed(0),
      p.balanceInv.toFixed(0),
      p.k401k.toFixed(0),
      p.roth.toFixed(0),
      (p.edu + p.property).toFixed(0),
      p.totalAssets.toFixed(0),
    ]);

    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map((e) => e.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `financial_projection_age_${projections[0]?.age || 40}_to_100.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="glass-panel chart-panel">
      <div className="chart-header">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <h2 style={{ fontSize: '17px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Table size={18} color="var(--accent-primary)" /> Annual Financial Ledger
            </h2>
            <button
              onClick={() => setShowHelper(!showHelper)}
              style={{
                background: 'none',
                border: 'none',
                color: showHelper ? 'var(--accent-primary)' : 'var(--text-dim)',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
              }}
              title="How do columns add up?"
            >
              <HelpCircle size={15} />
            </button>
          </div>
          <p style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            Annual cash flow & asset balance log (Age {projections[0]?.age || 40} to 100)
          </p>
        </div>

        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap', width: '100%', maxWidth: '300px' }}>
          <div className="search-input-wrapper" style={{ minWidth: '130px', flex: 1, position: 'relative' }}>
            <Search size={14} className="search-icon" style={{ position: 'absolute', left: '11px', top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none', color: 'var(--text-dim)', zIndex: 2 }} />
            <input
              type="text"
              placeholder="Search age or year..."
              value={searchAge}
              onChange={(e) => setSearchAge(e.target.value)}
              className="form-input ledger-search-input"
              style={{
                paddingLeft: '38px',
                height: '34px',
                fontSize: '12px',
                width: '100%',
              }}
            />
          </div>

          <button
            onClick={exportCSV}
            className="tab-btn"
            style={{
              background: 'rgba(59, 130, 246, 0.15)',
              color: 'var(--accent-primary)',
              border: '1px solid rgba(59, 130, 246, 0.3)',
              padding: '6px 12px',
              fontSize: '12px',
            }}
          >
            <Download size={13} /> Export CSV
          </button>
        </div>
      </div>

      {/* Math Explanation Helper Box */}
      {showHelper && (
        <div
          style={{
            background: 'rgba(15, 23, 42, 0.95)',
            border: '1px solid var(--border-card)',
            borderRadius: '10px',
            padding: '12px 16px',
            fontSize: '12px',
            color: 'var(--text-muted)',
            lineHeight: 1.6,
          }}
        >
          <strong style={{ color: 'var(--accent-cyan)' }}>How columns add up to Total Net Assets:</strong>
          <ul style={{ paddingLeft: '18px', marginTop: '6px' }}>
            <li>
              <strong>Total Net Assets</strong> = <span style={{ color: '#fff' }}>Cash</span> +{' '}
              <span style={{ color: '#fff' }}>Growth</span> +{' '}
              <span style={{ color: '#fff' }}>Balanced</span> +{' '}
              <span style={{ color: '#fff' }}>401(k)</span> +{' '}
              <span style={{ color: '#fff' }}>Roth IRA</span>
              {hasOtherAssets ? ' + Other Assets (Property/Edu)' : ''}.
            </li>
            <li>
              <strong>Net Flow Reconciliation:</strong>{' '}
              <em>Net Flow</em> = <span style={{ color: '#fff' }}>Income</span> -{' '}
              <span style={{ color: '#fff' }}>Expenses</span> -{' '}
              <span style={{ color: '#fff' }}>401(k) Contrib</span> -{' '}
              <span style={{ color: '#fff' }}>Roth Contrib</span>. Employee retirement contributions are subtracted from paycheck cash flow so they are not double-counted.
            </li>
            <li>
              <strong>Year 1 (Starting Age):</strong> Displays your starting asset basis. The <em>Net Flow</em> earned during this year compounds into your Cash & Investments starting in Year 2.
            </li>
            {hasMarketYear && (
              <li>
                <strong>Market Rates Visibility:</strong> Each asset column displays the exact historical return applied for that calendar year (S&P 500 on Growth/401k/Roth, FBALX on Balanced, and cash yield on Cash).
              </li>
            )}
          </ul>
        </div>
      )}

      <div className="ledger-container" style={{ maxHeight: '480px', overflowY: 'auto' }}>
        <table className="ledger-table">
          <thead>
            <tr>
              <th style={{ width: '45px' }}>Age</th>
              <th style={{ width: '55px' }}>Status</th>
              {hasMarketYear && <th style={{ textAlign: 'center', width: '65px' }}>Mkt Year</th>}
              <th>Income</th>
              <th>Taxes</th>
              {hasLifeInsurance && <th>Life Ins</th>}
              {hasGifts && <th>Gifts</th>}
              <th>Expenses</th>
              <th>401(k) Contrib</th>
              <th>Roth Contrib</th>
              <th>Net Flow</th>
              <th>Cash</th>
              <th>Growth</th>
              <th>Balanced</th>
              <th>401(k)</th>
              <th>Roth IRA</th>
              {hasOtherAssets && <th>Other Assets</th>}
              <th style={{ color: 'var(--accent-primary)', background: 'rgba(59, 130, 246, 0.15)' }}>
                Total Assets
              </th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((p) => (
              <tr key={p.age} className={p.isRetired ? 'retired-row' : ''}>
                <td style={{ textAlign: 'center', fontWeight: 600, color: 'var(--accent-cyan)' }}>{p.age}</td>
                <td style={{ textAlign: 'center' }}>
                  <span className={p.isRetired ? 'badge-sm badge-warning' : 'badge-sm badge-success'}>
                    {p.isRetired ? 'Retire' : 'Work'}
                  </span>
                </td>
                {hasMarketYear && (
                  <td style={{ textAlign: 'center' }}>
                    <span
                      style={{
                        fontSize: '11px',
                        fontWeight: 700,
                        color: 'var(--accent-cyan)',
                        padding: '2px 5px',
                        borderRadius: '4px',
                        background: 'rgba(6, 182, 212, 0.12)',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {p.marketYear}
                    </span>
                  </td>
                )}
                <td style={{ color: 'var(--accent-success)' }}>{formatCurrency(p.totalIncome)}</td>
                <td style={{ color: 'var(--text-muted)' }}>{formatCurrency(p.incomeTax)}</td>
                {hasLifeInsurance && (
                  <td style={{ color: p.lifeInsurancePremium > 0 ? 'var(--accent-warning)' : 'var(--text-dim)' }}>
                    {p.lifeInsurancePremium > 0 ? formatCurrency(p.lifeInsurancePremium) : '—'}
                  </td>
                )}
                {hasGifts && (
                  <td style={{ color: p.giftAmount > 0 ? 'var(--accent-warning)' : 'var(--text-dim)' }}>
                    {p.giftAmount > 0 ? formatCurrency(p.giftAmount) : '—'}
                  </td>
                )}
                <td style={{ color: 'var(--accent-danger)' }}>{formatCurrency(p.totalExpense)}</td>
                <td style={{ color: p.contrib401k > 0 ? 'var(--accent-purple)' : 'var(--text-dim)' }}>
                  {p.contrib401k > 0 ? formatCurrency(p.contrib401k) : '—'}
                </td>
                <td style={{ color: p.rothContrib > 0 ? 'var(--accent-cyan)' : 'var(--text-dim)' }}>
                  {p.rothContrib > 0 ? formatCurrency(p.rothContrib) : '—'}
                </td>
                <td style={{ fontWeight: 600, color: p.deficit >= 0 ? 'var(--accent-success)' : 'var(--accent-warning)' }}>
                  {p.deficit >= 0 ? `+${formatCurrency(p.deficit)}` : formatCurrency(p.deficit)}
                </td>
                <td>
                  <div>{formatCurrency(p.cash)}</div>
                  {hasMarketYear && (
                    <div style={{ fontSize: '9.5px', color: 'var(--accent-cyan)', opacity: 0.9 }}>
                      +{(p.appliedCashRate * 100).toFixed(1)}%
                    </div>
                  )}
                </td>
                <td>
                  <div>{formatCurrency(p.growthInv)}</div>
                  {hasMarketYear && (
                    <div style={{ fontSize: '9.5px', fontWeight: 600, color: p.appliedGrowthRate >= 0 ? 'var(--accent-success)' : 'var(--accent-danger)' }}>
                      {p.appliedGrowthRate >= 0 ? '+' : ''}{(p.appliedGrowthRate * 100).toFixed(1)}%
                    </div>
                  )}
                </td>
                <td>
                  <div>{formatCurrency(p.balanceInv)}</div>
                  {hasMarketYear && (
                    <div style={{ fontSize: '9.5px', fontWeight: 600, color: p.appliedBalanceRate >= 0 ? 'var(--accent-success)' : 'var(--accent-danger)' }}>
                      {p.appliedBalanceRate >= 0 ? '+' : ''}{(p.appliedBalanceRate * 100).toFixed(1)}%
                    </div>
                  )}
                </td>
                <td>
                  <div>{formatCurrency(p.k401k)}</div>
                  {hasMarketYear && (
                    <div style={{ fontSize: '9.5px', fontWeight: 600, color: p.appliedGrowthRate >= 0 ? 'var(--accent-success)' : 'var(--accent-danger)' }}>
                      {p.appliedGrowthRate >= 0 ? '+' : ''}{(p.appliedGrowthRate * 100).toFixed(1)}%
                    </div>
                  )}
                </td>
                <td>
                  <div>{formatCurrency(p.roth)}</div>
                  {hasMarketYear && (
                    <div style={{ fontSize: '9.5px', fontWeight: 600, color: p.appliedGrowthRate >= 0 ? 'var(--accent-success)' : 'var(--accent-danger)' }}>
                      {p.appliedGrowthRate >= 0 ? '+' : ''}{(p.appliedGrowthRate * 100).toFixed(1)}%
                    </div>
                  )}
                </td>
                {hasOtherAssets && <td>{formatCurrency(p.edu + p.property)}</td>}
                <td style={{ fontWeight: 700, color: 'var(--accent-primary)', background: 'rgba(59, 130, 246, 0.08)' }}>
                  {formatCurrency(p.totalAssets)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
