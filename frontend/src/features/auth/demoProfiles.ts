import type { DemoProfileId } from '../../api/auth'

export interface DemoProfile {
  id: DemoProfileId
  initials: string
  name: string
  city: string
  diet: string
  allergens: string
  budget: number
}

export const DEMO_PROFILES: readonly DemoProfile[] = [
  {
    id: 'vegetarian',
    initials: 'AS',
    name: 'Aarav Sharma',
    city: 'Bengaluru',
    diet: 'Vegetarian',
    allergens: 'Peanut',
    budget: 300,
  },
  {
    id: 'jain',
    initials: 'PJ',
    name: 'Priya Jain',
    city: 'Mumbai',
    diet: 'Jain',
    allergens: 'None',
    budget: 500,
  },
  {
    id: 'nonvegetarian',
    initials: 'RV',
    name: 'Rahul Verma',
    city: 'Delhi',
    diet: 'Non-vegetarian',
    allergens: 'Shellfish',
    budget: 800,
  },
]
