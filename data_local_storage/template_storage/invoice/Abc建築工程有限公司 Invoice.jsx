export default function Template({ props, setProps }) {
  const formatCurrency = (amount) => {
    const num = Number(amount);
    if (isNaN(num)) return '—';
    return '$' + num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  const addItem = () => {
    setProps(prev => ({
      ...prev,
      items: [...prev.items, {
        id: Date.now().toString(),
        description: '{{description}}',
        quantity: 1,
        unit: '{{unit}}',
        unit_price: 0,
        discount: '{{discount}}',
        amount: 0
      }]
    }));
  };

  const deleteItem = (index) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.filter((_, i) => i !== index)
    }));
  };

  const updateItem = (index, field, value) => {
    setProps(prev => ({
      ...prev,
      items: prev.items.map((item, i) => {
        if (i === index) {
          const updatedItem = { ...item, [field]: value };
          if (field === 'quantity' || field === 'unit_price') {
            updatedItem.amount = (parseFloat(updatedItem.quantity) || 0) * (parseFloat(updatedItem.unit_price) || 0);
          }
          return updatedItem;
        }
        return item;
      })
    }));
  };

  const totalAmount = props.items?.reduce((sum, item) => sum + (parseFloat(item.amount) || 0), 0) || 0;

  return (
    <div className="relative w-full font-sans text-sm pb-20">
      <header className="mb-6">
        <div style={{ textAlign: 'center', marginBottom: '30px', borderBottom: '2px solid #d1d5db', paddingBottom: '20px' }}>
          <h1 style={{ fontSize: '20px', fontWeight: 'bold', margin: '0 0 5px 0' }}>
            浚 珀 工 程 顧 問 有 限 公 司
          </h1>
          <div style={{ fontSize: '16px', marginBottom: '10px' }}>
            CHUNPAK ENGINEERING CONSULTANCY, LTD.
          </div>
          <h2 style={{ fontSize: '18px', fontWeight: 'bold', margin: '15px 0 0 0' }}>
            發票單 INVOICE SHEET
          </h2>
        </div>
      </header>

      <section className="meta-info mb-6">
        <div style={{ marginBottom: '25px' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', marginBottom: '15px' }}>
            <div>
              <div style={{ display: 'flex', marginBottom: '8px' }}>
                <span style={{ fontWeight: 'bold', minWidth: '80px', whiteSpace: 'nowrap', flexShrink: 0 }}>客戶：</span>
                <input 
                  value={props.customer_name || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, customer_name: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
                />
              </div>
              <div style={{ display: 'flex', marginBottom: '8px' }}>
                <span style={{ fontWeight: 'bold', minWidth: '80px', whiteSpace: 'nowrap', flexShrink: 0 }}>地址：</span>
                <input 
                  value={props.customer_address || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, customer_address: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
                />
              </div>
            </div>
            <div>
              <div style={{ display: 'flex', marginBottom: '8px' }}>
                <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>發票編號：</span>
                <input 
                  value={props.invoice_number || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, invoice_number: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
                />
              </div>
              <div style={{ display: 'flex', marginBottom: '8px' }}>
                <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>日期：</span>
                <input 
                  value={props.invoice_date || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, invoice_date: e.target.value }))}
                  className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
                />
              </div>
            </div>
          </div>
          <div style={{ marginTop: '15px' }}>
            <div style={{ display: 'flex', marginBottom: '8px' }}>
              <span style={{ fontWeight: 'bold', minWidth: '100px', whiteSpace: 'nowrap', flexShrink: 0 }}>項目名稱：</span>
              <input 
                value={props.project_name || ''}
                onChange={(e) => setProps(prev => ({ ...prev, project_name: e.target.value }))}
                className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #e5e7eb' }}
              />
            </div>
          </div>
        </div>
      </section>

      <section className="quotation-table mb-6">
        <div style={{ marginBottom: '30px' }}>
          <table style={{ tableLayout: "fixed",  width: '100%', borderCollapse: 'collapse', fontSize: '10px' }}>
            <thead>
              <tr style={{ backgroundColor: '#f9fafb' }}>
                <th className="w-[8%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>序號</th>
                <th className="w-[30%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>內容</th>
                <th className="w-[10%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>數量</th>
                <th className="w-[10%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>單位</th>
                <th className="w-[15%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>單價（澳門元）</th>
                <th className="w-[12%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>折扣</th>
                <th className="w-[15%]" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'center', fontWeight: 'bold' }}>小計（澳門元）</th>
              </tr>
            </thead>
            <tbody>
              {(props.items || []).map((item, index) => (
                <tr key={item.id || index}>
                  <td className="w-[8%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'center' }}>
                    {index + 1}
                  </td>
                  <td className="w-[30%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'left' }}>
                    <textarea
                      value={item.description || ''}
                      onChange={(e) => updateItem(index, 'description', e.target.value)}
                      className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30 resize-none"
                      style={{ font: 'inherit', color: 'inherit', padding: 0 }}
                      rows={Math.max(1, (item.description || '').split('\n').length)}
                    />
                  </td>
                  <td className="w-[10%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'center' }}>
                    <input
                      type="number"
                      value={item.quantity || ''}
                      onChange={(e) => updateItem(index, 'quantity', e.target.value)}
                      className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                      style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'center' }}
                    />
                  </td>
                  <td className="w-[10%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'center' }}>
                    <input
                      value={item.unit || ''}
                      onChange={(e) => updateItem(index, 'unit', e.target.value)}
                      className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                      style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'center' }}
                    />
                  </td>
                  <td className="w-[15%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'right' }}>
                    <input
                      type="number"
                      value={item.unit_price || ''}
                      onChange={(e) => updateItem(index, 'unit_price', e.target.value)}
                      className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                      style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'right' }}
                    />
                  </td>
                  <td className="w-[12%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'center' }}>
                    <input
                      value={item.discount || ''}
                      onChange={(e) => updateItem(index, 'discount', e.target.value)}
                      className="bg-transparent border-none outline-none w-full focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                      style={{ font: 'inherit', color: 'inherit', padding: 0, textAlign: 'center' }}
                    />
                  </td>
                  <td className="w-[15%]" style={{ border: '1px solid #e5e7eb', padding: '8px', textAlign: 'right' }}>
                    {item.amount || 0}
                  </td>
                  {props.interactive && (
                    <td style={{ border: 'none', padding: '8px', textAlign: 'center' }}>
                      <button
                        onClick={() => deleteItem(index)}
                        className="text-red-500 hover:text-red-700"
                        style={{ fontSize: '16px', background: 'none', border: 'none', cursor: 'pointer' }}
                      >
                        ×
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr style={{ backgroundColor: '#f9fafb', fontWeight: 'bold' }}>
                <td colSpan="6" style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'right' }}>總計：</td>
                <td style={{ border: '2px solid #d1d5db', padding: '10px', textAlign: 'right' }}>
                  {totalAmount}
                </td>
              </tr>
            </tfoot>
          </table>
          {props.interactive && (
            <button
              onClick={addItem}
              className="mt-4 px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
              style={{ fontSize: '12px' }}
            >
              Add Item
            </button>
          )}
        </div>
      </section>

      <footer className="mt-8 pt-4">
        <div style={{ marginTop: '40px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '40px' }}>
          <div data-layout-id="customer_signature_block">
            <div style={{ marginBottom: '30px' }}>
              <div data-layout-id="customer_label" style={{ fontWeight: 'bold', marginBottom: '5px' }}>客戶簽名：</div>
              <div data-layout-id="customer_signature">
                <SignatureField fieldKey="customer_signature" label="" props={props} setProps={setProps} />
              </div>
              <div data-layout-id="customer_date" style={{ fontSize: '10px' }}>
                日期：
                <input
                  value={props.customer_signature_date || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, customer_signature_date: e.target.value }))}
                  className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #ccc', width: '100px' }}
                />
              </div>
            </div>
          </div>
          <div data-layout-id="company_signature_block">
            <div style={{ marginBottom: '30px' }}>
              <div data-layout-id="company_label" style={{ fontWeight: 'bold', marginBottom: '5px' }}>公司代表簽名：</div>
              <div data-layout-id="company_signature">
                <SignatureField fieldKey="company_signature" label="" props={props} setProps={setProps} />
              </div>
              <div data-layout-id="company_date" style={{ fontSize: '10px' }}>
                日期：
                <input
                  value={props.company_signature_date || ''}
                  onChange={(e) => setProps(prev => ({ ...prev, company_signature_date: e.target.value }))}
                  className="bg-transparent border-none outline-none focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
                  style={{ font: 'inherit', color: 'inherit', padding: 0, borderBottom: '1px solid #ccc', width: '100px' }}
                />
              </div>
            </div>
          </div>
        </div>

        <div data-layout-id="footer_contact" style={{ marginTop: '30px', textAlign: 'center', fontSize: '10px' }}>
          <div>此發票單一式兩份，客戶及本公司各執一份</div>
          <div style={{ marginTop: '5px' }}>This invoice is issued in duplicate, one copy for client and one for company</div>
        </div>
      </footer>
    </div>
  );
}