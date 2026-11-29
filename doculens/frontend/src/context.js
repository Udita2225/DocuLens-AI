import { createContext, useContext } from 'react'

// language: response language chosen in the top bar; openPage(docId, page): opens the source-page viewer.
export const AppContext = createContext({ language: 'English', openPage: () => {}, docs: [] })
export const useApp = () => useContext(AppContext)
