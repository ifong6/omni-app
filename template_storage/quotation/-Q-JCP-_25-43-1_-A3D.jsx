const Template = ({ props, setProps }) => {
  const formatCurrency = (amount) => {
    if (!amount || Number(amount) === 0) return '—';
    return '$' + Number(amount).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  // Auto-calculate totals
  const subtotal = props.items?.reduce((sum, item) => sum + (item.quantity * item.unit_price), 0) || 0;
  const total = subtotal;

  // Helper for updating table items
  const updateItem = (index, field, value) => {
    const newItems = [...(props.items || [])];
    newItems[index] = { ...newItems[index], [field]: value };
    setProps({ ...props, items: newItems });
  };

  const deleteItem = (index) => {
    const newItems = props.items?.filter((_, i) => i !== index) || [];
    setProps({ ...props, items: newItems });
  };

  const addItem = () => {
    const newItems = [...(props.items || [])];
    newItems.push({
      description: "{{item_description}}",
      quantity: 0,
      unit: "{{unit}}",
      unit_price: 0
    });
    setProps({ ...props, items: newItems });
  };

  return (
    <div className="relative w-full font-sans text-sm">
      <header className="text-center mb-10">
        <h1 id="company_name_cn" className="text-[28px] font-semibold tracking-[0.15em] text-black mb-2" style={{ fontWeight: 700, fontSize: '28px', letterSpacing: '4px', textAlign: 'center' }}>浚珀工程顧問有限公司</h1>
        <p id="company_name_en" className="text-base font-semibold tracking-wider text-black" style={{ fontWeight: 700, fontSize: '16px', textAlign: 'center' }}>CHUNPAK ENGINEERING CONSULTANCY, LTD.</p>
      </header>

      <section className="meta-info mb-12">
        <div className="flex justify-between">
          <div className="space-y-2">
            <div className="flex">
              <span className="w-16 flex-shrink-0">客戶：</span>
              <span>{props.customer_name}</span>
            </div>
            <div className="flex">
              <span className="w-16 flex-shrink-0">地址：</span>
              <span style={{ whiteSpace: "pre-wrap" }}>{props.customer_address}</span>
            </div>
          </div>
          <div className="space-y-2">
            <div className="flex">
              <span className="w-16 flex-shrink-0">編號：</span>
              <span>{props.quotation_number}</span>
            </div>
            <div className="flex">
              <span className="w-16 flex-shrink-0">日期：</span>
              <span>{props.date}</span>
            </div>
          </div>
        </div>

        <div className="text-center mb-8 mt-12">
          <h2 id="document_title" className="text-2xl font-bold underline decoration-1 underline-offset-8" style={{ fontWeight: 700, fontSize: '24px', textAlign: 'center' }}>報價單 Quotation</h2>
        </div>

        <div className="mb-4">
          <span className="font-bold">項目名稱：</span>
          <span>{props.project_name}</span>
        </div>
      </section>

      <section className="quotation-table mb-6">
        <table className="w-full border-collapse border border-black">
          <thead>
            <tr>
              <th id="th_no" className="w-[8%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>序號</th>
              <th id="th_desc" className="w-[44%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>內容</th>
              <th id="th_qty" className="w-[10%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>數量</th>
              <th id="th_unit" className="w-[10%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>單位</th>
              <th id="th_price" className="w-[14%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>單價（澳門元）</th>
              <th id="th_amount" className="w-[14%] border border-black py-3 px-2 font-bold text-center align-middle" style={{ fontWeight: 700, textAlign: 'center' }}>小計（澳門元）</th>
              {props.interactive && <th className="w-[8%] border border-black py-3 px-2"></th>}
            </tr>
          </thead>
          <tbody>
            {(props.items || []).map((item, index) => (
              <tr key={index}>
                <td className="border border-black py-4 px-2 text-center align-middle">{index + 1}</td>
                <td className="border border-black py-4 px-3 align-middle">
                  {props.interactive ? (
                    <textarea
                      value={item.description || ""}
                      onChange={(e) => updateItem(index, 'description', e.target.value)}
                      className="bg-transparent outline-none w-full resize-none"
                      rows={2}
                    />
                  ) : (
                    <span style={{ whiteSpace: "pre-wrap" }}>{item.description}</span>
                  )}
                </td>
                <td className="border border-black py-4 px-2 text-center align-middle">
                  {props.interactive ? (
                    <input
                      type="number"
                      value={item.quantity || 0}
                      onChange={(e) => updateItem(index, 'quantity', parseFloat(e.target.value) || 0)}
                      className="bg-transparent outline-none w-full text-center"
                    />
                  ) : (
                    <span>{item.quantity}</span>
                  )}
                </td>
                <td className="border border-black py-4 px-2 text-center align-middle">
                  {props.interactive ? (
                    <input
                      type="text"
                      value={item.unit || ""}
                      onChange={(e) => updateItem(index, 'unit', e.target.value)}
                      className="bg-transparent outline-none w-full text-center"
                    />
                  ) : (
                    <span>{item.unit}</span>
                  )}
                </td>
                <td className="border border-black py-4 px-3 text-right align-middle">
                  {props.interactive ? (
                    <input
                      type="number"
                      step="0.01"
                      value={item.unit_price || 0}
                      onChange={(e) => updateItem(index, 'unit_price', parseFloat(e.target.value) || 0)}
                      className="bg-transparent outline-none w-full text-right"
                    />
                  ) : (
                    <span>{formatCurrency(item.unit_price)}</span>
                  )}
                </td>
                <td className="border border-black py-4 px-3 text-right align-middle">
                  {formatCurrency(((item.quantity || 0) * (item.unit_price || 0)))}
                </td>
                {props.interactive && (
                  <td className="border border-black py-4 px-2 text-center align-middle">
                    <button
                      onClick={() => deleteItem(index)}
                      className="text-red-500 hover:text-red-700 font-bold"
                    >
                      ×
                    </button>
                  </td>
                )}
              </tr>
            ))}
            <tr>
              <td id="total_label" className="border border-black py-4 px-3 text-right font-bold align-middle" colSpan={props.interactive ? 5 : 5} style={{ fontWeight: 700, textAlign: 'right' }}>
                總金額（澳門元）：
              </td>
              <td className="border border-black py-4 px-3 text-right font-bold align-middle">{formatCurrency(total)}</td>
              {props.interactive && <td className="border border-black py-4 px-2"></td>}
            </tr>
          </tbody>
        </table>
        {props.interactive && (
          <button
            onClick={addItem}
            className="mt-4 px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
          >
            Add Item
          </button>
        )}
      </section>

      <section className="remarks mb-16">
        <p id="remarks_label" className="font-bold mb-2" style={{ fontWeight: 700, textAlign: 'left' }}>備註：</p>
        {props.interactive ? (
          <textarea
            value={props.remarks || ""}
            onChange={(e) => setProps({ ...props, remarks: e.target.value })}
            className="w-full bg-transparent outline-none border border-gray-300 p-2 rounded resize-none"
            rows={6}
            style={{ whiteSpace: "pre-wrap" }}
          />
        ) : (
          <div style={{ whiteSpace: "pre-wrap" }}>{props.remarks}</div>
        )}
      </section>

      <footer className="flex justify-between mt-12">
        <div className="w-64">
          <p className="mb-12">客戶簽署</p>
          <SignatureField fieldKey="customer_signature" label="" props={props} setProps={setProps}   />
          <div className="space-y-2 mt-4">
            <p>姓名：</p>
            <p>日期：</p>
          </div>
        </div>
        <div className="w-64">
          <div className="border-b border-black h-8 mb-4 mt-8"></div>
          <div className="space-y-2">
            <p>姓名： <span>{props.signatory_name}</span></p>
            <p>日期： <span>{props.signatory_date}</span></p>
          </div>
        </div>

        <div className="mt-24 flex justify-between text-sm gap-8 w-full absolute bottom-0">
          <div id="footer_address" style={{ fontSize: '12px', textAlign: 'left' }}>地址：澳門宋玉生廣場180號東南亞商業中心4樓A</div>
          <div id="footer_phone" style={{ fontSize: '12px', textAlign: 'center' }}>電話：(853)28530688</div>
          <div id="footer_email" style={{ fontSize: '12px', textAlign: 'right' }}>email:chunpak.consultancy@gmail.com</div>
        </div>
      </footer>
    </div>
  );
};